import pytest
from store import Store

from waterneed import population


@pytest.fixture
def store(monkeypatch):
    """A made-up store instead of the real one."""
    made_up = Store()
    monkeypatch.setattr(population, "STORE", made_up.address)
    monkeypatch.setattr(population, "WAIT", 0)
    population.forget()
    yield made_up
    population.forget()
    made_up.close()
