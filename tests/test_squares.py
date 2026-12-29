import numpy as np
import pytest

from waterneed import squares


@pytest.fixture
def made_up(monkeypatch, tmp_path):
    """A small grid: towns 7, 8 and 70,000 in one tile, country 3 all over the next one, and a hole in between."""
    first = np.zeros((512, 512), "int32")
    first[100:200, 50:300] = 7
    first[150:160, 299:301] = 8
    first[511, 511] = 70_000
    whole = np.full((512, 512), 3, "int32")
    np.savez(tmp_path / "squares.npz", **squares.pack({(4, 2): first, (5, 2): whole, (9, 9): np.zeros((512, 512), "int32")}))
    monkeypatch.setattr(squares, "FILE", tmp_path / "squares.npz")
    squares.forget()
    yield first
    squares.forget()


def test_a_tile_comes_back_as_it_was(made_up):
    np.testing.assert_array_equal(squares.tile(4, 2), made_up)
    assert (squares.tile(5, 2) == 3).all()


def test_no_tile_means_no_place(made_up):
    for key in ((0, 0), (9, 9), (-1, 2), (5000, 2)):
        assert not squares.tile(*key).any()


def test_a_window_across_tiles(made_up):
    window = squares.window(4 * 512 + 510, 2 * 512 + 510, 4, 3)
    assert window.tolist() == [[0, 0, 3, 3], [0, 70_000, 3, 3], [0, 0, 0, 0]]


def test_where_a_place_is(made_up):
    assert squares.tiles_with([8]) == [(4, 2)]
    assert sorted(squares.tiles_with([3, 70_000])) == [(4, 2), (5, 2)]
    assert squares.tiles_with([4]) == []
    assert squares.tiles_with([0]) == []
