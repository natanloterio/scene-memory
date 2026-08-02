# Baseline Implementations for Benchmark Comparison

## Overview
To properly validate scene_memory performance, we need to implement and test against established baseline architectures.

## Baseline 1: Traditional RAG System

### Implementation Plan
```python
# benchmark_testing/baselines/rag/traditional_rag.py
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

class TraditionalRAG:
    def __init__(self):
        self.encoder = SentenceTransformer('all-MiniLM-L6-v2')
        self.index = faiss.IndexFlatL2(384)  # 384-dim embeddings
        self.documents = []
        
    def add_documents(self, docs):
        """Add documents to the RAG system"""
        self.documents.extend(docs)
        
        # Encode documents
        embeddings = self.encoder.encode(docs)
        
        # Add to FAISS index
        self.index.add(embeddings.astype('float32'))
        
    def search(self, query, k=5):
        """Search for relevant documents"""
        # Encode query
        query_embedding = self.encoder.encode([query])
        
        # Search in FAISS index
        distances, indices = self.index.search(query_embedding.astype('float32'), k)
        
        # Return results
        results = []
        for i, idx in enumerate(indices[0]):
            if idx < len(self.documents):
                results.append({
                    'document': self.documents[idx],
                    'distance': float(distances[0][i])
                })
                
        return results
```

## Baseline 2: Database-Based Memory

### Implementation Plan
```python
# benchmark_testing/baselines/database/db_memory.py
import sqlite3
import json
from datetime import datetime

class DatabaseMemory:
    def __init__(self, db_path=':memory:'):
        self.conn = sqlite3.connect(db_path)
        self._create_tables()
        
    def _create_tables(self):
        """Create memory tables"""
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS memory_slots (
                id TEXT PRIMARY KEY,
                content TEXT,
                metadata TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )
        ''')
        
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS relations (
                source_id TEXT,
                target_id TEXT,
                relation_type TEXT,
                strength REAL,
                created_at TIMESTAMP
            )
        ''')
        
    def add(self, key, content, metadata=None):
        """Add item to memory"""
        self.conn.execute('''
            INSERT OR REPLACE INTO memory_slots 
            (id, content, metadata, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (key, content, json.dumps(metadata or {}), 
              datetime.now(), datetime.now()))
        
        self.conn.commit()
        
    def search(self, query):
        """Search memory using SQL LIKE"""
        cursor = self.conn.execute('''
            SELECT id, content, metadata FROM memory_slots
            WHERE content LIKE ? OR metadata LIKE ?
        ''', (f'%{query}%', f'%{query}%'))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'id': row[0],
                'content': row[1],
                'metadata': json.loads(row[2])
            })
            
        return results
```

## Baseline 3: Simple Caching System

### Implementation Plan
```python
# benchmark_testing/baselines/caching/simple_cache.py
import time
from collections import OrderedDict

class SimpleCache:
    def __init__(self, max_size=1000):
        self.cache = OrderedDict()
        self.max_size = max_size
        
    def get(self, key):
        """Get item from cache"""
        if key in self.cache:
            # Move to end (most recently used)
            self.cache.move_to_end(key)
            return self.cache[key]
        return None
        
    def put(self, key, value, ttl=3600):
        """Put item in cache"""
        # Remove oldest items if cache is full
        if len(self.cache) >= self.max_size:
            self.cache.popitem(last=False)
            
        self.cache[key] = {
            'value': value,
            'timestamp': time.time(),
            'ttl': ttl
        }
        
        # Move to end (most recently used)
        self.cache.move_to_end(key)
        
    def search(self, query):
        """Simple text search in cache"""
        results = []
        current_time = time.time()
        
        for key, item in self.cache.items():
            # Check if item is expired
            if current_time - item['timestamp'] > item['ttl']:
                continue
                
            # Simple text matching
            if query.lower() in str(item['value']).lower():
                results.append({
                    'key': key,
                    'value': item['value'],
                    'timestamp': item['timestamp']
                })
                
        return results
```

## Implementation Timeline

### Week 1: RAG Baseline
- [ ] Implement vector encoding
- [ ] Implement FAISS indexing
- [ ] Implement search functionality
- [ ] Test with sample data

### Week 2: Database Baseline
- [ ] Implement SQLite storage
- [ ] Implement CRUD operations
- [ ] Implement search functionality
- [ ] Test with sample data

### Week 3: Caching Baseline
- [ ] Implement LRU cache
- [ ] Implement TTL management
- [ ] Implement search functionality
- [ ] Test with sample data

## Integration with Benchmark Tests

### Adapter Pattern
```python
# benchmark_testing/baselines/adapter.py
class BaselineAdapter:
    def __init__(self, baseline_system):
        self.system = baseline_system
        
    def run_locomo_test(self, context, questions):
        """Run LoCoMo test on baseline system"""
        # Load context
        for item in context:
            self.system.add(item['key'], item['content'], item['metadata'])
            
        # Run questions
        results = []
        for question in questions:
            start_time = time.time()
            result = self.system.search(question)
            end_time = time.time()
            
            results.append({
                'question': question,
                'result': result,
                'latency': end_time - start_time
            })
            
        return results
```

## Performance Monitoring

### Resource Tracking
```python
# benchmark_testing/baselines/monitor.py
import psutil
import time

class ResourceMonitor:
    def __init__(self):
        self.process = psutil.Process()
        
    def start_monitoring(self):
        """Start resource monitoring"""
        self.start_time = time.time()
        self.start_memory = self.process.memory_info().rss
        self.start_cpu = self.process.cpu_percent()
        
    def stop_monitoring(self):
        """Stop resource monitoring and return metrics"""
        end_time = time.time()
        end_memory = self.process.memory_info().rss
        end_cpu = self.process.cpu_percent()
        
        return {
            'execution_time': end_time - self.start_time,
            'memory_used': end_memory - self.start_memory,
            'cpu_percent': end_cpu
        }
```

## Testing Strategy

### 1. Functional Testing
- Verify all baseline systems can store and retrieve data
- Test search functionality with various query types
- Validate multi-hop reasoning capabilities

### 2. Performance Testing
- Measure query latency
- Track memory usage
- Monitor CPU utilization
- Count external API calls

### 3. Accuracy Testing
- Compare retrieval accuracy
- Validate multi-hop reasoning results
- Test temporal consistency

## Data Preparation

### Synthetic Datasets
```python
# benchmark_testing/datasets/generate_data.py
import random
import json

def generate_locomo_dataset(size=1000):
    """Generate synthetic dataset for LoCoMo benchmark"""
    persons = []
    companies = []
    relationships = []
    
    # Generate entities
    for i in range(size):
        person = {
            'id': f'person_{i}',
            'name': f'Person {i}',
            'works_at': f'company_{random.randint(0, size//10)}',
            'lives_in': f'city_{random.randint(0, size//50)}'
        }
        persons.append(person)
        
        if i < size//10:  # Fewer companies
            company = {
                'id': f'company_{i}',
                'name': f'Company {i}',
                'industry': random.choice(['Tech', 'Finance', 'Healthcare', 'Retail']),
                'founded_by': f'person_{random.randint(0, size)}'
            }
            companies.append(company)
            
    return {'persons': persons, 'companies': companies}
```

This documentation provides the foundation for implementing baseline systems to properly compare scene_memory performance against established architectures.
