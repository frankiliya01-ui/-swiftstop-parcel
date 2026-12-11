import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds_core import BST, Deque, DynamicArray, Graph, HashTable, LinkedList, MinHeap, Queue, Stack, Trie, UnionFind


def test_dynamic_array():
    a = DynamicArray(2)
    for i in range(9):
        a.append(i)
    a.insert(0, -1)
    assert a[0] == -1 and a.pop(0) == -1
    assert a.to_list() == list(range(9))


def test_linked_list():
    ll = LinkedList([1, 2, 3])
    ll.prepend(0)
    ll.remove(2)
    assert ll.to_list() == [0, 1, 3]


def test_stack_queue_deque():
    s = Stack([1, 2])
    s.push(3)
    assert s.pop() == 3
    q = Queue(2)
    for i in range(5):
        q.enqueue(i)
    assert [q.dequeue() for _ in range(5)] == list(range(5))
    d = Deque(2)
    d.append(1)
    d.appendleft(0)
    d.append(2)
    assert d.to_list() == [0, 1, 2] and d.pop() == 2 and d.popleft() == 0


def test_hash_and_heap():
    h = HashTable(4)
    for i in range(30):
        h.put(f"k{i}", i)
    assert h.get("k7") == 7 and "k9" in h and h.delete("k9")
    hp = MinHeap()
    for p, v in [(5, "e"), (1, "a"), (3, "c")]:
        hp.push(p, v)
    assert [hp.pop() for _ in range(3)] == ["a", "c", "e"]


def test_bst_and_trie():
    t = BST()
    for k in [5, 3, 8, 1, 4]:
        t.insert(k, k)
    assert [k for k, _ in t.inorder()] == [1, 3, 4, 5, 8]
    assert [k for k, _ in t.range_query(3, 5)] == [3, 4, 5]
    tr = Trie()
    tr.insert("数据", 1)
    tr.insert("数据结构", 2)
    assert tr.autocomplete("数据") == [("数据", 1), ("数据结构", 2)]


def test_graph_and_union_find():
    g = Graph()
    g.add_edge("A", "B", 2)
    g.add_edge("B", "C", 3)
    g.add_edge("A", "C", 10)
    path, dist = g.shortest_path("A", "C")
    assert path == ["A", "B", "C"] and dist == 5
    uf = UnionFind()
    uf.union("A", "B")
    uf.union("B", "C")
    assert uf.connected("A", "C") and uf.group_count == 1
