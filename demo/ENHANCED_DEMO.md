# Enhanced Scene Memory Demo

This demo showcases the enhanced capabilities of the scene memory system, including:

## New Capabilities Demonstrated

### 1. Filtering During Traversal (Qdrant-like approach)
- **Performance**: Filters are applied during graph traversal rather than post-processing
- **Precision**: Irrelevant paths are pruned early, improving result relevance
- **Compatibility**: Works seamlessly with existing canonical slot resolution

### 2. Spatial Indexing Structures
- **R-tree**: Efficient bounding box queries for spatial data
- **HNSW (Hierarchical Navigable Small World)**: High-dimensional similarity search
- **Quadtree/Octree**: Spatial partitioning for 2D/3D data

### 3. Hybrid Indexing
- **Multi-structure**: Combines R-tree, HNSW, and Quadtree/Octree
- **Weighted scoring**: Configurable weights for different index types
- **Flexible querying**: Supports multiple query types simultaneously

### 4. Context-Aware Traversal
- **Metadata filtering**: Filter by confidence, source, type, recency
- **Relation type inference**: Automatic categorization of relations
- **Dynamic adaptation**: Context-aware filter updates during traversal

## Running the Demo

```bash
python3 demo/enhanced_scene_demo.py
```

## Key Features

### Filtering During Traversal
The demo shows how filters can be applied during traversal to prune irrelevant paths early:

```python
# High confidence filter
high_conf_filters = FilterBuilder().with_metadata("confidence", lambda x: x >= 0.95).build()
result = resolve_chain(scene, "Where does Alice live?", filters=high_conf_filters)
```

### Spatial Indexing
The demo demonstrates various spatial indexing approaches:

```python
# R-tree for bounding box queries
rtree = RTree()
rtree.insert("Alice|residence", (2.2, 48.8, 2.5, 48.9))
european_locations = rtree.query_range((0.0, 40.0, 10.0, 60.0))

# HNSW for similarity search
hnsw = HNSWGraph()
hnsw.add_node("Alice|residence", [0.1, 0.2, 0.3, 0.4])
similar = hnsw.search([0.15, 0.25, 0.35, 0.45], k=2)
```

### Hybrid Indexing
The demo showcases the hybrid approach combining multiple indexing structures:

```python
# Hybrid index with configurable weights
config = HybridIndexConfig(
    rtree_weight=0.4,
    hnsw_weight=0.4,
    quadtree_octree_weight=0.2
)
hybrid_index = HybridIndex(config)

# Multi-structure query
hybrid_results = hybrid_index.query_hybrid(
    query_bounding_box=(0.0, 40.0, 10.0, 60.0),  # Spatial
    query_embedding=[0.15, 0.25, 0.35, 0.45],    # Similarity
    query_coordinates=(2.0, 48.0, 3.0, 49.0),    # Coordinates
    k=3
)
```

## Benefits

1. **Performance**: Early pruning of irrelevant paths during traversal
2. **Precision**: Context-aware filtering improves result relevance  
3. **Scalability**: Efficient indexing for large knowledge bases
4. **Flexibility**: Multiple filter types and combinations supported
5. **Backward Compatibility**: All existing functionality preserved

## Integration with Chat Demo

The chat demo has been enhanced to support simple filtering commands:
- Add "alta confiança" to questions for high-confidence filtering
- Add "localização" to questions for location-based filtering

Example:
```
Onde Alice mora com alta confiança?
```

This demonstrates how the enhanced capabilities can be integrated into real-world applications while maintaining backward compatibility.