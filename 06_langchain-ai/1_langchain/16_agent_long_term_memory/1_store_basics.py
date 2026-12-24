"""Long-term memory = a store. Here is the store alone - no model, no agent.

A store keeps JSON documents (dicts). Every document has an address:

    namespace  a tuple, like a folder path:   ("memories", "jana")
    key        a name inside that folder:     "dog"
    value      the document itself:           {"fact": "has a dog called Rex"}

The checkpointer (lesson 15) saves the messages of ONE thread. The store is
not tied to any thread. Every conversation can read and write it.

    uv run 1_store_basics.py
"""

from langgraph.store.memory import InMemoryStore

store = InMemoryStore()  # in RAM, like InMemorySaver. PostgresStore: see 4_postgres.py


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


# --- 1. put = write (a second put with the same key overwrites) -----------------
title("1) put - write facts into two namespaces")

store.put(("memories", "jana"), "home", {"fact": "lives in Brno"})
store.put(("memories", "jana"), "dog", {"fact": "has a dog called Rex"})
store.put(("memories", "jana"), "food", {"fact": "is vegetarian"})
store.put(("memories", "petr"), "home", {"fact": "lives in Ostrava"})
store.put(("settings", "jana"), "style", {"answers": "short"})  # not only memories

print("  5 documents written")

# --- 2. get = read one document by its address ----------------------------------
title("2) get - read one document by namespace + key")

item = store.get(("memories", "jana"), "dog")
print(f"  value:   {item.value}")
print(f"  created: {item.created_at:%Y-%m-%d %H:%M:%S}  updated: {item.updated_at:%H:%M:%S}")

# --- 3. search = list a namespace (the prefix is enough) -------------------------
title("3) search - everything in ('memories', 'jana')")

for item in store.search(("memories", "jana")):
    print(f"  {item.key:<6} {item.value}")

# --- 4. namespaces never mix ----------------------------------------------------
title("4) Petr's namespace holds only Petr's facts")

for item in store.search(("memories", "petr")):
    print(f"  {item.key:<6} {item.value}")

print(f"\n  all namespaces: {store.list_namespaces()}")

# --- 5. filter and delete -------------------------------------------------------
title("5) search with a filter, then delete")

hits = store.search(("memories", "jana"), filter={"fact": "is vegetarian"})
print(f"  filter fact == 'is vegetarian' -> {[item.key for item in hits]}")

store.delete(("memories", "jana"), "food")
print(f"  after delete: {[item.key for item in store.search(('memories', 'jana'))]}")

print(
    "\nTakeaway: namespace + key + dict. The namespace is your isolation "
    "boundary - put the user id in it, and users never see each other's facts."
)
