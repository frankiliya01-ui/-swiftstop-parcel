"""Boundary cases for the shared data structures (handbook 8.5: empty, full, duplicate, invalid)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds_core import BST, Deque, DynamicArray, Graph, HashTable, MinHeap, Queue, Stack, Trie, UnionFind


def test_empty_structures_raise_instead_of_crashing():
    for pop in (Stack().pop, Queue().dequeue, Deque().popleft, Deque().pop, MinHeap().pop, DynamicArray().pop):
        with pytest.raises(IndexError):
            pop()


def test_dynamic_array_rejects_bad_index():
    a = DynamicArray(items=[1, 2, 3])
    with pytest.raises(IndexError):
        a[3]
    with pytest.raises(IndexError):
        a.insert(10, 0)
    assert a[-1] == 3


def test_queue_wraps_around_and_grows():
    q = Queue(2)
    q.enqueue(1)
    q.enqueue(2)
    assert q.dequeue() == 1
    q.enqueue(3)          # wraps to the start of the array
    q.enqueue(4)          # forces a resize
    assert q.to_list() == [2, 3, 4] and q.capacity >= 3


def test_hash_table_duplicate_key_overwrites():
    h = HashTable(4)
    h.put("100001", "a")
    h.put("100001", "b")
    assert len(h) == 1 and h.get("100001") == "b"
    assert h.get("missing") is None and not h.delete("missing")


def test_heap_equal_priorities_keep_insertion_order():
    hp = MinHeap()
    for code in ["x", "y", "z"]:
        hp.push(12, code)
    assert [hp.pop() for _ in range(3)] == ["x", "y", "z"]


def test_bst_range_edges_and_delete():
    t = BST()
    for k in [5, 3, 8, 1, 4, 9]:
        t.insert(k, k)
    assert [k for k, _ in t.range_query(1, 1)] == [1]
    assert t.range_query(20, 30) == []
    assert t.delete(5) and not t.delete(5)
    assert [k for k, _ in t.inorder()] == [1, 3, 4, 8, 9]


def test_trie_missing_prefix():
    tr = Trie()
    tr.insert("Alice Chen", "100001")
    assert tr.autocomplete("Zed") == [] and not tr.starts_with("Zed")
    assert tr.search("Alice") is None  # a prefix is not a full name


def test_graph_unreachable_and_closed_road():
    g = Graph()
    g.add_edge("Station", "Dorm 1", 6)
    g.add_node("Island")
    path, dist = g.shortest_path("Station", "Island")
    assert path == [] and dist == float("inf")
    g.remove_edge("Station", "Dorm 1")
    assert len(g.components()) == 3


def test_union_find_duplicate_union():
    uf = UnionFind()
    assert uf.union("A", "B")
    assert not uf.union("B", "A")
    assert uf.group_count == 1
