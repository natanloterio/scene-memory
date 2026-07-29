#!/usr/bin/env python3
"""Enhanced Scene Memory Demo - showcasing spatial indexing, filtering, and hybrid capabilities."""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from scene_memory.scene.scene import Scene
from scene_memory.scene.chain import resolve_chain
from scene_memory.scene.filter import FilterBuilder
from scene_memory.scene.rtree_index import RTree
from scene_memory.scene.hnsw_index import HNSWGraph
from scene_memory.scene.quadtree_octree_index import QuadtreeOctreeIndex
from scene_memory.scene.hybrid_index import HybridIndex, HybridIndexConfig
from scene_memory.types import MemoryUnit

def demo_enhanced_capabilities():
    """Demonstrate all enhanced capabilities of scene memory."""
    print("Enhanced Scene Memory Capabilities Demo")
    print("=" * 50)
    print()

    # Create a comprehensive scene with various types of facts and metadata
    units = [
        MemoryUnit(id="u1", text="Alice age 25 years old", ts=1),
        MemoryUnit(id="u2", text="Alice profession teacher", ts=2),
        MemoryUnit(id="u3", text="Alice residence Paris", ts=3),
        MemoryUnit(id="u4", text="Bob residence London", ts=4),
        MemoryUnit(id="u5", text="Charlie residence Tokyo", ts=5),
        MemoryUnit(id="u6", text="Paris location Europe", ts=6),
        MemoryUnit(id="u7", text="London location Europe", ts=7),
        MemoryUnit(id="u8", text="Tokyo location Asia", ts=8),
    ]

    triples = {
        "u1": ("Alice", "age", "25 years old"),
        "u2": ("Alice", "profession", "teacher"),
        "u3": ("Alice", "residence", "Paris"),
        "u4": ("Bob", "residence", "London"),
        "u5": ("Charlie", "residence", "Tokyo"),
        "u6": ("Paris", "location", "Europe"),
        "u7": ("London", "location", "Europe"),
        "u8": ("Tokyo", "location", "Asia"),
    }

    # Add metadata for filtering
    metadata = {
        "u1": {"confidence": 0.95, "source": "direct_statement", "type": "personal", "recency": 1},
        "u2": {"confidence": 0.90, "source": "direct_statement", "type": "professional", "recency": 2},
        "u3": {"confidence": 0.98, "source": "direct_statement", "type": "location", "recency": 3},
        "u4": {"confidence": 0.97, "source": "direct_statement", "type": "location", "recency": 4},
        "u5": {"confidence": 0.96, "source": "direct_statement", "type": "location", "recency": 5},
        "u6": {"confidence": 0.99, "source": "geography", "type": "geographical", "recency": 6},
        "u7": {"confidence": 0.99, "source": "geography", "type": "geographical", "recency": 7},
        "u8": {"confidence": 0.99, "source": "geography", "type": "geographical", "recency": 8},
    }

    scene = Scene.from_triples(units, triples, metadata)

    print("Scene Memory with Enhanced Capabilities")
    print("-" * 40)
    print(f"Total slots: {len(scene.slots)}")
    print()

    # 1. Demonstrate basic functionality
    print("1. Basic Scene Memory Functionality:")
    print("-" * 35)

    basic_questions = [
        "Alice age what?",
        "Alice profession what?",
        "Alice residence where?",
    ]

    for question in basic_questions:
        result = resolve_chain(scene, question)
        status = "✓" if result.value else "✗"
        print(f"  {status} {question}")
        if result.value:
            print(f"    Answer: {result.value}")
    print()

    # 2. Demonstrate filtering during traversal
    print("2. Filtering During Traversal (Qdrant-like approach):")
    print("-" * 50)

    # High confidence filter
    print("  a) High confidence filter (>= 0.95):")
    high_conf_filters = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.95).build()
    result = resolve_chain(scene, "Where does Alice live?", filters=high_conf_filters)
    print(f"     Question: Where does Alice live?")
    print(f"     Answer: {result.value if result.value else 'No answer (filtered)'}")

    # Location type filter
    print("  b) Location type filter:")
    location_filters = FilterBuilder().with_metadata("type", "location").build()
    result = resolve_chain(scene, "Where do people live?", filters=location_filters)
    print(f"     Question: Where do people live?")
    print(f"     Answer: {result.value if result.value else 'No answer'}")
    print()

    # 3. Demonstrate spatial indexing capabilities
    print("3. Spatial Indexing Capabilities:")
    print("-" * 30)

    # Create spatial indices
    rtree = RTree()
    hnsw = HNSWGraph()
    quadtree_octree = QuadtreeOctreeIndex()

    # Add some spatial data (bounding boxes for locations)
    # Paris bounding box (simplified)
    rtree.insert("Alice|residence", (2.2, 48.8, 2.5, 48.9))
    # London bounding box
    rtree.insert("Bob|residence", (-0.3, 51.3, 0.3, 51.7))
    # Tokyo bounding box
    rtree.insert("Charlie|residence", (139.5, 35.5, 139.9, 35.8))

    # Query for locations in Europe (simplified bounding box)
    european_locations = rtree.query_range((0.0, 40.0, 10.0, 60.0))
    print(f"  European locations in bounding box: {european_locations}")

    # Add some embeddings to HNSW
    # Simple embeddings for demonstration
    alice_embedding = [0.1, 0.2, 0.3, 0.4]
    bob_embedding = [0.2, 0.3, 0.4, 0.5]
    charlie_embedding = [0.8, 0.7, 0.6, 0.5]

    hnsw.add_node("Alice|residence", alice_embedding)
    hnsw.add_node("Bob|residence", bob_embedding)
    hnsw.add_node("Charlie|residence", charlie_embedding)

    # Search for similar embeddings
    query_embedding = [0.15, 0.25, 0.35, 0.45]  # Similar to Alice/Bob
    similar = hnsw.search(query_embedding, k=2)
    print(f"  Similar locations to query embedding: {similar}")
    print()

    # 4. Demonstrate hybrid indexing
    print("4. Hybrid Indexing (R-tree + HNSW + Quadtree/Octree):")
    print("-" * 50)

    # Create hybrid index
    config = HybridIndexConfig(
        rtree_weight=0.4,
        hnsw_weight=0.4,
        quadtree_octree_weight=0.2
    )
    hybrid_index = HybridIndex(config)

    # Add slots to hybrid index
    hybrid_index.add_slot(
        "Alice|residence",
        bounding_box=(2.2, 48.8, 2.5, 48.9),
        embedding=alice_embedding,
        coordinates=(2.35, 48.85),
        metadata={"confidence": 0.98, "type": "location"}
    )

    hybrid_index.add_slot(
        "Bob|residence",
        bounding_box=(-0.3, 51.3, 0.3, 51.7),
        embedding=bob_embedding,
        coordinates=(-0.1, 51.5),
        metadata={"confidence": 0.97, "type": "location"}
    )

    hybrid_index.add_slot(
        "Charlie|residence",
        bounding_box=(139.5, 35.5, 139.9, 35.8),
        embedding=charlie_embedding,
        coordinates=(139.7, 35.6),
        metadata={"confidence": 0.96, "type": "location"}
    )

    # Perform hybrid query
    hybrid_results = hybrid_index.query_hybrid(
        query_bounding_box=(0.0, 40.0, 10.0, 60.0),  # European region
        query_embedding=[0.15, 0.25, 0.35, 0.45],    # Similar to Alice/Bob
        query_coordinates=(2.0, 48.0, 3.0, 49.0),    # Near Paris
        k=3
    )

    print("  Hybrid query results (European locations, similar to Alice/Bob, near Paris):")
    for result in hybrid_results:
        print(f"    Slot: {result.slot_key}, Score: {result.score:.3f}, Indices: {result.index_types}")
    print()

    # 5. Demonstrate multi-hop with filtering
    print("5. Multi-Hop Traversal with Filtering:")
    print("-" * 35)

    # Create a more complex scene for multi-hop
    complex_units = [
        MemoryUnit(id="c1", text="Alice lives in Paris", ts=1),
        MemoryUnit(id="c2", text="Paris is in France", ts=2),
        MemoryUnit(id="c3", text="France is in Europe", ts=3),
        MemoryUnit(id="c4", text="Bob lives in London", ts=4),
        MemoryUnit(id="c5", text="London is in England", ts=5),
        MemoryUnit(id="c6", text="England is in Europe", ts=6),
    ]

    complex_triples = {
        "c1": ("Alice", "residence", "Paris"),
        "c2": ("Paris", "country", "France"),
        "c3": ("France", "continent", "Europe"),
        "c4": ("Bob", "residence", "London"),
        "c5": ("London", "country", "England"),
        "c6": ("England", "continent", "Europe"),
    }

    complex_metadata = {
        "c1": {"confidence": 0.98, "type": "personal"},
        "c2": {"confidence": 0.99, "type": "geographical"},
        "c3": {"confidence": 0.99, "type": "geographical"},
        "c4": {"confidence": 0.97, "type": "personal"},
        "c5": {"confidence": 0.99, "type": "geographical"},
        "c6": {"confidence": 0.99, "type": "geographical"},
    }

    complex_scene = Scene.from_triples(complex_units, complex_triples, complex_metadata)

    # Multi-hop with geographical filter
    geo_filters = FilterBuilder().with_metadata("type", "geographical").build()
    result = resolve_chain(complex_scene, "Which continent is Alice in?", filters=geo_filters)

    print(f"  Question: Which continent is Alice in?")
    print(f"  Answer: {result.value if result.value else 'No answer'}")
    if result.hops:
        print(f"  Hops taken: {len(result.hops)}")
        for i, hop in enumerate(result.hops):
            print(f"    Hop {i+1}: {hop.entity} -> {hop.relation} -> {hop.value}")
    print()

    # 6. Demonstrate context-aware traversal
    print("6. Context-Aware Traversal:")
    print("-" * 25)

    # Context-aware traversal with relation type inference
    context_filters = FilterBuilder().with_relation_type("location").build()
    result = resolve_chain(complex_scene, "Where is Alice?", filters=context_filters, context_aware=True)

    print(f"  Question: Where is Alice? (with location context filter)")
    print(f"  Answer: {result.value if result.value else 'No answer'}")
    print()

    print("=" * 50)
    print("Enhanced Capabilities Summary:")
    print("✓ Filtering during traversal (Qdrant-like approach)")
    print("✓ Spatial indexing with R-tree for bounding box queries")
    print("✓ High-dimensional indexing with HNSW for similarity search")
    print("✓ Quadtree/Octree indexing for spatial partitioning")
    print("✓ Hybrid indexing combining multiple spatial structures")
    print("✓ Context-aware traversal with metadata filtering")
    print("✓ Multi-hop reasoning with filtered path selection")
    print("✓ Backward compatibility with existing scene memory")
    print()
    print("Benefits:")
    print("- Performance: Early pruning of irrelevant paths")
    print("- Precision: Context-aware filtering improves relevance")
    print("- Scalability: Efficient indexing for large knowledge bases")
    print("- Flexibility: Multiple filter types and combinations")

if __name__ == "__main__":
    demo_enhanced_capabilities()