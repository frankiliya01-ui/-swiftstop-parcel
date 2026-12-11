"""check.py -- run this before starting the system.

Usage:
    python check.py          # Chinese labels
    python check.py --en     # English labels (English edition)
"""
import sys

from ds_core import BST, Deque, DynamicArray, Graph, HashTable, LinkedList, MinHeap, Queue, Stack, Trie, UnionFind

EN = "--en" in sys.argv


def main() -> None:
    checks = []

    a = DynamicArray(2)
    for i in range(5):
        a.append(i)
    checks.append(("动态数组", "Dynamic array", a.to_list() == [0, 1, 2, 3, 4] and a.capacity >= 5))

    ll = LinkedList([1, 2])
    ll.prepend(0)
    ll.append(3)
    checks.append(("单链表", "Singly linked list", ll.to_list() == [0, 1, 2, 3]))

    st = Stack([1, 2])
    st.push(3)
    checks.append(("栈", "Stack", st.pop() == 3 and st.peek() == 2))

    q = Queue(2)
    for i in range(4):
        q.enqueue(i)
    checks.append(("循环队列", "Circular queue", [q.dequeue() for _ in range(4)] == [0, 1, 2, 3]))

    dq = Deque(2)
    dq.append(1)
    dq.appendleft(0)
    checks.append(("双端队列", "Deque", dq.to_list() == [0, 1] and dq.popleft() == 0))

    ht = HashTable(4)
    ht.put("k", 42)
    checks.append(("哈希表", "Hash table", ht.get("k") == 42))

    hp = MinHeap()
    for p in [3, 1, 2]:
        hp.push(p, p)
    checks.append(("小顶堆", "Min-heap", [hp.pop() for _ in range(3)] == [1, 2, 3]))

    bst = BST()
    for k in [2, 1, 3]:
        bst.insert(k, k)
    checks.append(("二叉搜索树", "BST", [k for k, _ in bst.inorder()] == [1, 2, 3]))

    trie = Trie()
    trie.insert("数据结构", 1)
    checks.append(("字典树", "Trie", trie.starts_with("数据") and trie.search("数据结构") == 1))

    g = Graph()
    g.add_edge("A", "B", 2)
    g.add_edge("B", "C", 3)
    checks.append(("图", "Graph", g.shortest_path("A", "C")[1] == 5))

    uf = UnionFind()
    uf.union("A", "B")
    checks.append(("并查集", "Union-find", uf.connected("A", "B")))

    title = "Data structure self-check" if EN else "数据结构自检"
    print("\n" + title + "\n" + "=" * 36)
    for zh, en, ok in checks:
        print(f"{'PASS' if ok else 'FAIL':4}  {en if EN else zh}")
    passed = sum(1 for _, _, ok in checks if ok)
    print("=" * 36)
    print(f"{passed}/{len(checks)} passed" if EN else f"通过 {passed}/{len(checks)}")
    if passed != len(checks):
        raise SystemExit(1)
    print("\nAll good. Start the app: python -m streamlit run app.py" if EN
          else "\n自检通过，可以运行：streamlit run app.py")


if __name__ == "__main__":
    main()
