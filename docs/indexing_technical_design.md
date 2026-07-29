# Indexing Technical Design

## Overview

This document provides the detailed technical design for integrating spatial and vector indexing structures into the scene memory system. It covers the enhanced data structures, algorithms, and integration approaches for each indexing component.

## Enhanced Slot Class

The Slot class needs to be extended to support spatial and semantic indexing while maintaining backward compatibility.

### Current Slot Structure
```python
class Slot:
    def __init__(self, subject: str, relation: str, value: str, timestamp: datetime = None):
        self.subject = subject
        self.relation = relation
        self.value = value
        self.timestamp = timestamp or datetime.now()
        self.signal_strength = 1.0
```

### Enhanced Slot Structure
```python
class Slot:
    def __init__(self, subject: str, relation: str, value: str, timestamp: datetime = None, 
                 embedding: List[float] = None, spatial_coords: Tuple[float, ...] = None):
        # Existing fields
        self.subject = subject
        self.relation = relation
        self.value = value
        self.timestamp = timestamp or datetime.now()
        self.signal_strength = 1.0
        
        # New indexing fields
        self.embedding = embedding or []  # High-dimensional vector representation
        self.spatial_coords = spatial_coords or ()  # Spatial coordinates for R-tree
        self.quadtree_path = []  # Path in quadtree structure
        self.cluster_id = None  # IVF cluster assignment
        self.quantized_vector = None  # Quantized representation for memory efficiency
```

### Slot Enhancement Considerations

1. **Embedding Generation**: Integration with embedding service for semantic representation
2. **Spatial Coordinates**: Mapping from semantic embeddings to spatial coordinates
3. **Memory Efficiency**: Quantized representations for large-scale deployments
4. **Backward Compatibility**: All new fields are optional to preserve existing functionality

## Enhanced Scene Class

The Scene class needs to be extended to manage multiple indexing layers.

### Current Scene Structure
```python
class Scene:
    def __init__(self):
        self.slots: Dict[Tuple[str, str], List[Slot]] = {}
        self.max_hops = 4
```

### Enhanced Scene Structure
```python
class Scene:
    def __init__(self):
        # Existing fields
        self.slots: Dict[Tuple[str, str], List[Slot]] = {}
        self.max_hops = 4
        
        # New indexing structures
        self.rtree_index = RTreeIndex()  # Spatial indexing
        self.hnsw_index = HNSWIndex()    # Semantic similarity indexing
        self.quadtree_index = QuadTreeIndex()  # 2D spatial partitioning
        self.ivf_index = IVFIndex()      # Clustering-based indexing
        self.temporal_index = TemporalIndex()  # Time-based indexing
        
        # Hybrid query routing
        self.query_router = HybridQueryRouter()
```

## R-Tree Implementation

### Core Data Structures

```python
class BoundingBox:
    def __init__(self, min_coords: Tuple[float, ...], max_coords: Tuple[float, ...]):
        self.min_coords = min_coords
        self.max_coords = max_coords
    
    def overlaps(self, other: 'BoundingBox') -> bool:
        # Implementation for bounding box overlap detection
        pass
    
    def contains(self, point: Tuple[float, ...]) -> bool:
        # Implementation for point containment check
        pass

class RTreeNode:
    def __init__(self, is_leaf: bool = False):
        self.is_leaf = is_leaf
        self.entries = []  # List of (bounding_box, child_node/slot) tuples
        self.bounding_box = None  # Minimum bounding box containing all entries

class RTreeIndex:
    def __init__(self, max_entries: int = 10):
        self.root = RTreeNode(is_leaf=True)
        self.max_entries = max_entries
    
    def insert(self, coords: Tuple[float, ...], slot: Slot):
        # Implementation for inserting a slot with coordinates
        pass
    
    def search_range(self, bounding_box: BoundingBox) -> List[Slot]:
        # Implementation for range query
        pass
    
    def nearest_neighbor(self, coords: Tuple[float, ...], k: int = 1) -> List[Slot]:
        # Implementation for nearest neighbor search
        pass
```

### Integration with Scene

```python
class Scene:
    # ... existing code ...
    
    def add_slot(self, slot: Slot):
        # Existing canonical key indexing
        key = (slot.subject, slot.relation)
        if key not in self.slots:
            self.slots[key] = []
        self.slots[key].append(slot)
        
        # New spatial indexing
        if slot.spatial_coords:
            self.rtree_index.insert(slot.spatial_coords, slot)
    
    def spatial_query(self, bounding_box: BoundingBox) -> List[Slot]:
        return self.rtree_index.search_range(bounding_box)
```

## HNSW Implementation

### Core Data Structures

```python
class HNSWNode:
    def __init__(self, slot: Slot, layer: int):
        self.slot = slot
        self.layer = layer
        self.neighbors = [[] for _ in range(layer + 1)]  # Neighbors per layer

class HNSWIndex:
    def __init__(self, M: int = 16, ef_construction: int = 200):
        self.M = M  # Maximum number of connections per node
        self.ef_construction = ef_construction  # Size of dynamic candidate list
        self.entry_point = None
        self.nodes = []  # All nodes in the graph
    
    def insert(self, slot: Slot):
        # Implementation for inserting a slot into the HNSW graph
        pass
    
    def search(self, query_embedding: List[float], k: int = 1, ef: int = 50) -> List[Slot]:
        # Implementation for approximate nearest neighbor search
        pass
```

### Integration with Scene

```python
class Scene:
    # ... existing code ...
    
    def add_slot(self, slot: Slot):
        # ... existing code ...
        
        # New semantic indexing
        if slot.embedding:
            self.hnsw_index.insert(slot)
    
    def semantic_query(self, query_embedding: List[float], k: int = 5) -> List[Slot]:
        return self.hnsw_index.search(query_embedding, k)
```

## QuadTree Implementation

### Core Data Structures

```python
class QuadTreeNode:
    def __init__(self, boundary: BoundingBox, capacity: int = 4):
        self.boundary = boundary
        self.capacity = capacity
        self.slots = []
        self.divided = False
        self.northeast = None
        self.northwest = None
        self.southeast = None
        self.southwest = None

class QuadTreeIndex:
    def __init__(self, boundary: BoundingBox):
        self.root = QuadTreeNode(boundary)
    
    def insert(self, slot: Slot):
        # Implementation for inserting a slot into the quadtree
        pass
    
    def query_range(self, boundary: BoundingBox) -> List[Slot]:
        # Implementation for range query
        pass
```

## IVF Implementation

### Core Data Structures

```python
class IVFIndex:
    def __init__(self, n_clusters: int = 100):
        self.n_clusters = n_clusters
        self.clusters = []  # Cluster centroids
        self.inverted_file = {}  # Mapping from cluster ID to slot IDs
        self.slot_embeddings = {}  # Mapping from slot ID to embedding
    
    def build(self, slots: List[Slot]):
        # Implementation for building IVF clusters
        pass
    
    def search(self, query_embedding: List[float], k: int = 5, n_probe: int = 10) -> List[Slot]:
        # Implementation for cluster-based search
        pass
```

## Hybrid Query Routing

### Query Router Design

```python
class HybridQueryRouter:
    def __init__(self):
        self.routing_weights = {
            'exact': 1.0,
            'semantic': 0.8,
            'spatial': 0.6,
            'temporal': 0.4
        }
    
    def route_query(self, query: Query) -> Dict[str, float]:
        # Analyze query characteristics and determine index layer weights
        weights = {}
        
        # Exact match queries get high weight for deterministic layer
        if query.exact_match:
            weights['exact'] = self.routing_weights['exact']
        
        # Semantic queries get high weight for HNSW
        if query.semantic_embedding:
            weights['semantic'] = self.routing_weights['semantic']
        
        # Spatial queries get high weight for R-tree/QuadTree
        if query.spatial_constraints:
            weights['spatial'] = self.routing_weights['spatial']
        
        # Temporal queries get weight for temporal index
        if query.time_range:
            weights['temporal'] = self.routing_weights['temporal']
        
        return weights

class Scene:
    # ... existing code ...
    
    def hybrid_query(self, query: Query) -> List[Slot]:
        # Get routing weights
        weights = self.query_router.route_query(query)
        
        # Collect results from different index layers
        results = {}
        
        if 'exact' in weights:
            results['exact'] = self.exact_match_query(query)
        
        if 'semantic' in weights:
            results['semantic'] = self.semantic_query(query.embedding)
        
        if 'spatial' in weights:
            results['spatial'] = self.spatial_query(query.spatial_bounds)
        
        if 'temporal' in weights:
            results['temporal'] = self.temporal_query(query.time_range)
        
        # Merge and score results
        return self.merge_results(results, weights)
```

## Quantization Implementation

### Product Quantization

```python
class ProductQuantizer:
    def __init__(self, n_subspaces: int, n_centroids: int):
        self.n_subspaces = n_subspaces
        self.n_centroids = n_centroids
        self.codebooks = []  # Centroids for each subspace
    
    def fit(self, embeddings: List[List[float]]):
        # Implementation for training the quantizer
        pass
    
    def encode(self, embedding: List[float]) -> List[int]:
        # Implementation for quantizing an embedding
        pass
    
    def decode(self, codes: List[int]) -> List[float]:
        # Implementation for reconstructing an embedding
        pass
```

## Temporal Indexing

### Temporal Index Design

```python
class TemporalIndex:
    def __init__(self):
        self.time_tree = {}  # Could be a B-tree or similar structure
    
    def insert(self, slot: Slot):
        # Insert slot based on timestamp
        pass
    
    def query_range(self, start_time: datetime, end_time: datetime) -> List[Slot]:
        # Query slots within time range
        pass
```

## Integration Considerations

### Memory Management

1. **Lazy Loading**: Load index structures on demand
2. **Incremental Updates**: Update indices incrementally rather than rebuilding
3. **Memory Pooling**: Reuse memory allocations for frequently created objects
4. **Compression**: Use quantization and other techniques to reduce memory footprint

### Performance Optimization

1. **Parallel Processing**: Use threading for index operations
2. **Caching**: Cache frequently accessed results
3. **Batch Operations**: Process multiple operations together
4. **Index Pruning**: Remove outdated entries periodically

### Scalability

1. **Sharding**: Distribute indices across multiple nodes
2. **Incremental Scaling**: Add capacity without full reindexing
3. **Distributed Queries**: Coordinate queries across multiple nodes
4. **Load Balancing**: Distribute query load evenly

## Testing Strategy

### Unit Tests

1. **Index Structure Tests**: Validate correctness of R-tree, HNSW, etc.
2. **Query Processing Tests**: Verify query routing and result merging
3. **Integration Tests**: Test interaction between components
4. **Performance Tests**: Benchmark query performance improvements

### Validation Metrics

1. **Accuracy**: Precision and recall for approximate matching
2. **Performance**: Query response time improvements
3. **Memory Usage**: Memory footprint of indexing structures
4. **Scalability**: Performance with increasing data volume

## Deployment Considerations

### Backward Compatibility

1. **Gradual Rollout**: Enable indexing features incrementally
2. **Feature Flags**: Control indexing features with configuration
3. **Fallback Mechanisms**: Maintain original query paths
4. **Data Migration**: Migrate existing data to new structures

### Monitoring and Observability

1. **Performance Metrics**: Track query performance improvements
2. **Error Rates**: Monitor for indexing-related errors
3. **Resource Usage**: Track memory and CPU usage
4. **Query Patterns**: Analyze query routing effectiveness

This technical design provides a comprehensive approach to integrating spatial and vector indexing structures into the scene memory system while maintaining backward compatibility and ensuring performance improvements.