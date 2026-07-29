# API Reference for Scene Memory Indexing System

## Overview

This document provides a comprehensive API reference for the scene memory indexing system. It covers all public interfaces, methods, and data structures available for interacting with the enhanced indexing capabilities.

## Core Classes

### Scene

The main class representing the scene memory with enhanced indexing capabilities.

#### Constructor
```python
Scene(slots: list[Slot] | None = None)
```

#### Properties
- `slots: dict[str, Slot]` - Dictionary of slots indexed by canonical key
- `rtree_index: RTree` - R-tree index for spatial queries
- `hnsw_graph: HNSWGraph` - HNSW graph for semantic similarity queries
- `spatial_index: SpatialIndex` - Unified spatial index interface

#### Methods

##### add_slot
```python
def add_slot(self, slot: Slot) -> None
```
Adds a slot to the scene memory and updates all relevant indexes.

Parameters:
- `slot` (Slot): The slot to add

##### remove_slot
```python
def remove_slot(self, slot: Slot) -> None
```
Removes a slot from the scene memory and updates all relevant indexes.

Parameters:
- `slot` (Slot): The slot to remove

##### get_slot
```python
def get_slot(self, subject: str, relation: str) -> Slot | None
```
Retrieves a slot by its canonical (subject, relation) key.

Parameters:
- `subject` (str): The subject of the slot
- `relation` (str): The relation of the slot

Returns:
- `Slot | None`: The matching slot or None if not found

##### query
```python
def query(self, q: Query) -> Answer
```
Processes a query using the enhanced indexing capabilities.

Parameters:
- `q` (Query): The query to process

Returns:
- `Answer`: The query result

##### spatial_query
```python
def spatial_query(self, query_box: Tuple[float, float, float, float]) -> List[Slot]
```
Performs a spatial query using the R-tree index.

Parameters:
- `query_box` (Tuple[float, float, float, float]): The bounding box for the query (min_x, min_y, max_x, max_y)

Returns:
- `List[Slot]`: List of slots within the query box

##### semantic_query
```python
def semantic_query(self, query_vector: List[float], k: int = 10) -> List[Tuple[Slot, float]]
```
Performs a semantic similarity query using the HNSW graph.

Parameters:
- `query_vector` (List[float]): The query vector
- `k` (int): The number of nearest neighbors to return (default: 10)

Returns:
- `List[Tuple[Slot, float]]`: List of (slot, similarity_score) tuples

##### hybrid_query
```python
def hybrid_query(self, 
                 exact_match_criteria: Dict[str, Any] | None = None,
                 spatial_criteria: Tuple[float, float, float, float] | None = None,
                 semantic_vector: List[float] | None = None,
                 filters: Dict[str, Any] | None = None) -> List[Tuple[Slot, float]]
```
Performs a hybrid query combining exact matching, spatial, and semantic criteria.

Parameters:
- `exact_match_criteria` (Dict[str, Any] | None): Criteria for exact matching
- `spatial_criteria` (Tuple[float, float, float, float] | None): Spatial bounding box
- `semantic_vector` (List[float] | None): Query vector for semantic similarity
- `filters` (Dict[str, Any] | None): Additional filters to apply

Returns:
- `List[Tuple[Slot, float]]`: List of (slot, hybrid_score) tuples

### Slot

Represents a single fact in the scene memory with enhanced indexing support.

#### Constructor
```python
Slot(subject: str, 
     relation: str, 
     value: str, 
     value_type: str = "str", 
     metadata: dict[str, any] = field(default_factory=dict),
     coordinates: Tuple[float, float] | None = None,
     embedding: List[float] | None = None)
```

#### Properties
- `subject` (str): The subject of the fact
- `relation` (str): The relation of the fact
- `value` (str): The value of the fact
- `value_type` (str): The type of the value
- `metadata` (dict[str, any]): Additional metadata
- `coordinates` (Tuple[float, float] | None): Spatial coordinates (x, y)
- `embedding` (List[float] | None): Semantic embedding vector
- `canonical_key` (str): The canonical key (subject:relation)

#### Methods

##### get_bounding_box
```python
def get_bounding_box(self) -> Tuple[float, float, float, float] | None
```
Returns the bounding box for this slot if it has spatial coordinates.

Returns:
- `Tuple[float, float, float, float] | None`: The bounding box (min_x, min_y, max_x, max_y) or None

##### get_embedding
```python
def get_embedding(self) -> List[float] | None
```
Returns the embedding vector for this slot.

Returns:
- `List[float] | None`: The embedding vector or None

### Query

Represents a query to the scene memory system.

#### Constructor
```python
Query(text: str, 
      wh: str | None = None, 
      filters: dict[str, any] | None = None,
      spatial_constraints: Tuple[float, float, float, float] | None = None,
      semantic_vector: List[float] | None = None)
```

#### Properties
- `text` (str): The query text
- `wh` (str | None): The wh-word of the query
- `filters` (dict[str, any] | None): Filters to apply
- `spatial_constraints` (Tuple[float, float, float, float] | None): Spatial constraints
- `semantic_vector` (List[float] | None): Semantic query vector

### Answer

Represents the result of a query.

#### Constructor
```python
Answer(text: str, 
       slots: list[Slot] | None = None, 
       confidence: float = 1.0,
       metadata: dict[str, any] = field(default_factory=dict))
```

#### Properties
- `text` (str): The answer text
- `slots` (list[Slot] | None): The slots that contributed to the answer
- `confidence` (float): The confidence score (0.0 to 1.0)
- `metadata` (dict[str, any]): Additional metadata

## Indexing Classes

### RTree

Implements an R-tree for efficient spatial indexing.

#### Constructor
```python
RTree(max_entries: int = 10, min_entries: int = 4)
```

#### Methods

##### insert
```python
def insert(self, slot: Slot) -> None
```
Inserts a slot into the R-tree.

Parameters:
- `slot` (Slot): The slot to insert

##### delete
```python
def delete(self, slot: Slot) -> bool
```
Deletes a slot from the R-tree.

Parameters:
- `slot` (Slot): The slot to delete

Returns:
- `bool`: True if the slot was deleted, False otherwise

##### search
```python
def search(self, query_box: Tuple[float, float, float, float]) -> List[Slot]
```
Searches for slots within a bounding box.

Parameters:
- `query_box` (Tuple[float, float, float, float]): The query bounding box

Returns:
- `List[Slot]`: List of matching slots

##### nearest_neighbor
```python
def nearest_neighbor(self, point: Tuple[float, float], k: int = 1) -> List[Tuple[Slot, float]]
```
Finds the k nearest neighbors to a point.

Parameters:
- `point` (Tuple[float, float]): The query point
- `k` (int): The number of neighbors to find (default: 1)

Returns:
- `List[Tuple[Slot, float]]`: List of (slot, distance) tuples

### HNSWGraph

Implements a Hierarchical Navigable Small World graph for semantic similarity search.

#### Constructor
```python
HNSWGraph(max_level: int = 5, ef_construction: int = 200, M: int = 16)
```

#### Methods

##### add_node
```python
def add_node(self, slot: Slot) -> None
```
Adds a slot to the HNSW graph.

Parameters:
- `slot` (Slot): The slot to add

##### search
```python
def search(self, query_vector: List[float], k: int = 10) -> List[Tuple[Slot, float]]
```
Searches for the k nearest neighbors to a query vector.

Parameters:
- `query_vector` (List[float]): The query vector
- `k` (int): The number of neighbors to find (default: 10)

Returns:
- `List[Tuple[Slot, float]]`: List of (slot, similarity_score) tuples

### Quadtree

Implements a quadtree for 2D spatial indexing.

#### Constructor
```python
Quadtree(boundary: Tuple[float, float, float, float], capacity: int = 4)
```

#### Methods

##### insert
```python
def insert(self, slot: Slot) -> bool
```
Inserts a slot into the quadtree.

Parameters:
- `slot` (Slot): The slot to insert

Returns:
- `bool`: True if the slot was inserted, False otherwise

##### query_range
```python
def query_range(self, query_box: Tuple[float, float, float, float]) -> List[Slot]
```
Queries for slots within a range.

Parameters:
- `query_box` (Tuple[float, float, float, float]): The query bounding box

Returns:
- `List[Slot]`: List of matching slots

## Utility Functions

### create_scene_from_slots
```python
def create_scene_from_slots(slots: List[Slot]) -> Scene
```
Creates a Scene instance from a list of slots.

Parameters:
- `slots` (List[Slot]): The slots to include in the scene

Returns:
- `Scene`: The created scene

### extract_slots_from_text
```python
def extract_slots_from_text(text: str) -> List[Slot]
```
Extracts slots from text using NLP techniques.

Parameters:
- `text` (str): The text to extract slots from

Returns:
- `List[Slot]`: The extracted slots

### generate_embedding
```python
def generate_embedding(text: str) -> List[float]
```
Generates an embedding vector for text.

Parameters:
- `text` (str): The text to generate an embedding for

Returns:
- `List[float]`: The generated embedding vector

## Configuration

### IndexConfiguration

Configuration class for index parameters.

#### Properties
- `rtree_max_entries` (int): Maximum entries per R-tree node (default: 10)
- `rtree_min_entries` (int): Minimum entries per R-tree node (default: 4)
- `hnsw_max_level` (int): Maximum level of HNSW graph (default: 5)
- `hnsw_ef_construction` (int): HNSW construction parameter (default: 200)
- `hnsw_M` (int): HNSW connectivity parameter (default: 16)
- `quadtree_capacity` (int): Maximum slots per quadtree node (default: 4)

## Exceptions

### SceneMemoryError
Base exception class for scene memory errors.

### SlotNotFoundError
Raised when a slot cannot be found.

### IndexingError
Raised when an indexing operation fails.

### QueryError
Raised when a query cannot be processed.

## Examples

### Basic Usage
```python
# Create slots
slot1 = Slot("John Smith", "birth_date", "1980-01-15")
slot2 = Slot("John Smith", "occupation", "Software Engineer", 
             coordinates=(40.7128, -74.0060))

# Create scene
scene = Scene([slot1, slot2])

# Query
query = Query("What is John Smith's birth_date?")
answer = scene.query(query)
print(answer.text)  # "John Smith's birth_date is 1980-01-15"
```

### Spatial Query
```python
# Spatial query
query_box = (40.7100, -74.0100, 40.7200, -74.0000)
nearby_slots = scene.spatial_query(query_box)
```

### Semantic Query
```python
# Semantic query
query_vector = generate_embedding("software professional")
similar_slots = scene.semantic_query(query_vector, k=5)
```

### Hybrid Query
```python
# Hybrid query
results = scene.hybrid_query(
    exact_match_criteria={"subject": "John Smith"},
    spatial_criteria=(40.7100, -74.0100, 40.7200, -74.0000),
    semantic_vector=generate_embedding("technology professional"),
    filters={"department": "Engineering"}
)
```

## Performance Considerations

### Query Complexity
- Exact match queries: O(1)
- Spatial queries: O(log n + k) where k is the number of results
- Semantic queries: O(log n) approximate
- Hybrid queries: Depends on combination of criteria

### Memory Usage
- Base scene memory: O(n) where n is the number of slots
- R-tree index: O(n)
- HNSW graph: O(n * d) where d is the dimensionality of embeddings
- Quadtree: O(n) in best case, O(n^2) in worst case

### Scalability
- Designed to handle up to millions of slots
- Indexes can be persisted to disk for large datasets
- Distributed deployment options available for very large datasets

## Backward Compatibility

All existing APIs continue to work without modification:
```python
# Existing code continues to work
scene = Scene()
scene.add_slot(Slot("John Smith", "birth_date", "1980-01-15"))
answer = scene.query(Query("What is John Smith's birth_date?"))
```

New features are additive and do not break existing functionality.