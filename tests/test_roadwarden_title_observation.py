"""Title screens must not report a default or previous character as current."""
from types import SimpleNamespace

from test_roadwarden_hour_projection import BASE, getter


def test_main_menu_suppresses_stats_and_inventory_then_restores_in_game():
    store = SimpleNamespace(**dict(BASE, main_menu=False, item_rations=3))
    read = getter(store)
    before = read()
    assert before[1]['coins'] == BASE['coins']
    store.main_menu = True
    assert read() == ([], {})
    assert store.item_rations == 3 and store.coins == BASE['coins']
    store.main_menu = False
    assert read() == before


def test_title_does_not_even_enumerate_inventory():
    class TitleStore:
        main_menu = True
        def __getattr__(self, name):
            raise AssertionError('No character observation on title: ' + name)
    assert getter(TitleStore())() == ([], {})
