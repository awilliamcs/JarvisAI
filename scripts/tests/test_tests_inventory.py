#!/usr/bin/env python3
"""
Tests of tests_inventory.py (scripts/tests_inventory.py): the test names read from each language, what counts
as a skip, and the comparison of a real repository with the base of its branch.

Run: python3 scripts/tests/test_tests_inventory.py -v   (standard library only)
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import tests_inventory as ti  # noqa: E402

PY = '''import pytest


class TestCart:
    @pytest.mark.skip(reason="later")
    def test_adds(self):
        assert 1

    def test_removes(self):
        pytest.skip("no stock service")

    def test_total(self):
        assert 1

    def helper(self):
        pass


@pytest.mark.parametrize("a", [
    1,
])
def test_each(a):
    assert a


@pytest.mark.xfail
def test_known_bug():
    assert 0

# def test_commented(): pass
'''

TS = '''
describe("cart", () => {
  it("adds", () => { expect(1).toBe(1) })
  it.skip("removes", () => {})
  // it("commented", () => {})
  xit('old', () => {})
  describe.skip("inner", () => { test("deep", () => {}) })
  it.each([[1], [2]])("each %i", (n) => {})
  test.step("not a test", () => {})
  it("body", function () { this.skip() })
  it.todo("later")
})
test("top", () => { const ok = /x/.test("abc") })
'''

GO = '''package cart

func TestAdds(t *testing.T) {
	t.Run("one item", func(t *testing.T) {})
}

func TestRemoves(t *testing.T) {
	t.Skip("later")
}

// func TestCommented(t *testing.T) {}
func helper() {}
'''

CS = '''namespace Shop.Tests;

public class CartTests
{
    [Fact]
    public async Task<int> Adds_item()
    {
    }

    [Fact(Skip = "flaky")]
    public void Removes_item() { }

    [Theory]
    [InlineData(1)]
    public void Each(int a) { }

    [Test]
    public void Inconclusive()
    {
        Assert.Ignore("no database");
    }

    // [Fact]
    public void NotATest() { }
}
'''

JAVA = '''class OrderTest {
    @Test
    void creates() {}

    @Test @Disabled("later")
    void cancels() {}

    @ParameterizedTest
    @CsvSource({
        "a,b",
    })
    void each(String a) {}

    @Test fun `kotlin name`() {}
}
'''


def running(found):
    return sorted(n for n, (total, skipped) in found.items() if total > skipped)


def skipped(found):
    return sorted(n for n, (total, skip) in found.items() if skip)


class ExtractTest(unittest.TestCase):
    def test_python(self):
        found = ti.extract("tests/test_cart.py", PY)
        self.assertEqual(running(found), ["TestCart.test_total", "test_each"])
        self.assertEqual(skipped(found), ["TestCart.test_adds", "TestCart.test_removes", "test_known_bug"])
        whole = ti.extract("tests/test_cart.py", "pytestmark = pytest.mark.skip\n\ndef test_a():\n    pass\n")
        self.assertEqual(skipped(whole), ["test_a"])  # the marker of the module covers every test
        in_class = ti.extract("tests/test_cart.py", "@unittest.skip('x')\nclass TestA:\n    def test_a(self):\n        pass\n")
        self.assertEqual(skipped(in_class), ["TestA.test_a"])

    def test_typescript(self):
        found = ti.extract("src/cart.spec.ts", TS)
        self.assertEqual(running(found), ["cart > adds", "cart > each %i", "top"])
        self.assertEqual(skipped(found), ["cart > body", "cart > inner > deep", "cart > later", "cart > old", "cart > removes"])

    def test_only_leaves_the_others_out(self):
        found = ti.extract("a.test.js", 'describe("a", () => { it.only("x", () => {}); it("y", () => {}) })\nit("z", () => {})')
        self.assertEqual((running(found), skipped(found)), (["a > x"], ["a > y", "z"]))
        group = ti.extract("a.test.js", 'fdescribe("a", () => { it("x", () => {}) })\ntest.describe("b", () => { test("y", () => {}) })')
        self.assertEqual((running(group), skipped(group)), (["a > x"], ["b > y"]))

    def test_go(self):
        found = ti.extract("cart/cart_test.go", GO)
        self.assertEqual(running(found), ["TestAdds", "TestAdds/one item"])
        self.assertEqual(skipped(found), ["TestRemoves"])

    def test_csharp_java_kotlin(self):
        found = ti.extract("Shop.Tests/CartTests.cs", CS)
        self.assertEqual(running(found), ["CartTests.Adds_item", "CartTests.Each"])
        self.assertEqual(skipped(found), ["CartTests.Inconclusive", "CartTests.Removes_item"])
        found = ti.extract("src/test/OrderTest.java", JAVA)
        self.assertEqual(running(found), ["OrderTest.creates", "OrderTest.each", "OrderTest.kotlin name"])
        self.assertEqual(skipped(found), ["OrderTest.cancels"])

    def test_language_not_covered_or_unreadable_text(self):
        self.assertEqual(ti.extract("tests/cart_test.rs", "#[test]\nfn adds() {}\n"), {})
        self.assertEqual(ti.extract("tests/test_a.py", None), {})
        self.assertEqual(ti.extract("a.test.ts", 'it("unbalanced", () => {'), {"unbalanced": [1, 0]})


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *args],
                          cwd=cwd, capture_output=True, text=True)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class CompareTest(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="jarvis-test-inventory-")
        git(self.repo, "init", "-q")
        self.put("tests/test_cart.py", "def test_adds():\n    assert 1\n\n\ndef test_removes():\n    assert 1\n")
        self.put("src/cart.spec.ts", 'describe("cart", () => {\n  it("adds", () => {})\n  it("removes", () => {})\n})\n')
        self.put("tests/cart_test.rs", "#[test]\nfn adds() {}\n")
        self.put("src/cart.py", "x = 1\n")
        self.commit("base")
        git(self.repo, "branch", "-M", "main")
        git(self.repo, "checkout", "-q", "-b", "feature/x")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def put(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def commit(self, msg):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", msg)

    def test_nothing_changed_in_the_tests(self):
        self.put("src/cart.py", "x = 2\n")
        res = ti.compare(self.repo)
        self.assertEqual((res["base_ref"], res["files"], res["gone"], res["skipped"], res["uncovered"]), ("main", 0, [], [], []))
        self.assertTrue(res["base"])

    def test_gone_skipped_and_added(self):
        self.put("tests/test_cart.py", "def test_adds():\n    pytest.skip('x')\n\n\ndef test_new():\n    assert 1\n")
        self.put("src/cart.spec.ts", 'describe("cart", () => {\n  it("adds", () => {})\n  it.skip("removes", () => {})\n})\n')
        self.commit("task 1")
        self.put("tests/cart_test.rs", "")
        res = ti.compare(self.repo)
        self.assertEqual(res["gone"], ["tests/test_cart.py::test_removes"])
        self.assertEqual(res["skipped"], ["src/cart.spec.ts::cart > removes", "tests/test_cart.py::test_adds"])
        self.assertEqual(res["uncovered"], ["tests/cart_test.rs"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ti.main(["--root", self.repo]), 1)
        self.assertIn("GONE  tests/test_cart.py::test_removes", out.getvalue())

    def test_renamed_file_and_test_moved_to_another_file_are_not_gone(self):
        git(self.repo, "mv", "tests/test_cart.py", "tests/test_basket.py")
        self.put("src/cart.spec.ts", 'describe("cart", () => {\n  it("adds", () => {})\n})\n')
        self.put("src/removal.spec.ts", 'describe("cart", () => {\n  it("removes", () => {})\n})\n')
        res = ti.compare(self.repo)
        self.assertEqual((res["gone"], res["skipped"]), ([], []))
        # moved, but skipped at the destination: it stopped running
        self.put("src/removal.spec.ts", 'describe("cart", () => {\n  it.skip("removes", () => {})\n})\n')
        self.assertEqual(ti.compare(self.repo)["gone"], ["src/cart.spec.ts::cart > removes"])

    def test_test_that_was_already_skipped_at_the_base_is_not_reported(self):
        self.put("tests/test_cart.py", "import pytest\n\n\n@pytest.mark.skip\ndef test_old():\n    assert 1\n")
        self.commit("more")
        git(self.repo, "branch", "-f", "main", "HEAD")
        os.remove(os.path.join(self.repo, "tests", "test_cart.py"))
        self.assertEqual(ti.compare(self.repo)["gone"], [])

    def test_base(self):
        os.remove(os.path.join(self.repo, "tests", "test_cart.py"))
        self.assertEqual(len(ti.compare(self.repo, "main")["gone"]), 2)
        res = ti.compare(self.repo, "no-such-ref")
        self.assertIsNone(res["base"])
        self.assertIn("--base-ref 'no-such-ref' is not a ref", res["reason"])
        git(self.repo, "checkout", "-q", "main")  # the checked out branch is not its own base
        res = ti.compare(self.repo)
        self.assertIsNone(res["base"])
        self.assertIn("no base branch to compare with", res["reason"])
        outside = tempfile.mkdtemp(prefix="jarvis-test-inventory-nogit-")
        try:
            self.assertEqual(ti.compare(outside)["reason"], "not a git repository")
        finally:
            shutil.rmtree(outside, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
