# orders-service

Small order service used as the fixed repository of the Jarvis IA evals. Python, standard library only.

- `orders/models.py` - the `Order` entity and its statuses
- `orders/repository.py` - in-memory repository
- `orders/service.py` - business operations
- `tests/` - `python -m unittest discover -s tests`
