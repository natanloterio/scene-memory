# LoCoMo Benchmark Dataset Specification

## Dataset Structure
The LoCoMo benchmark focuses on multi-hop reasoning, temporal consistency, and inferencing across extended multi-session conversations.

## Core Test Areas

### 1. Multi-hop Reasoning
- 3-hop, 4-hop, and 5-hop reasoning chains
- Entity resolution across contexts
- Relation chaining with disambiguation

### 2. Temporal Reasoning
- Time-based queries
- Event sequence understanding
- Temporal consistency checks

### 3. Inferencing Capabilities
- Implicit relationship detection
- Contextual inference
- Logical deduction chains

## Sample Dataset Format

```json
{
  "dataset_name": "LoCoMo_Complete",
  "version": "1.0",
  "test_cases": [
    {
      "id": "locomo_001",
      "context": [
        {
          "session_id": "sess_001",
          "timestamp": "2023-01-01T10:00:00Z",
          "speaker": "user",
          "text": "Alice works at Google and lives in Mountain View",
          "triples": [
            ["Alice", "works_at", "Google"],
            ["Alice", "lives_in", "Mountain View"]
          ]
        },
        {
          "session_id": "sess_001", 
          "timestamp": "2023-01-01T10:05:00Z",
          "speaker": "assistant",
          "text": "Google is a technology company headquartered in Mountain View, founded by Larry Page and Sergey Brin",
          "triples": [
            ["Google", "is", "technology company"],
            ["Google", "headquartered_in", "Mountain View"],
            ["Google", "founded_by", "Larry Page"],
            ["Google", "founded_by", "Sergey Brin"]
          ]
        }
      ],
      "query": "Where does the founder of Alice's company live?",
      "expected_answer": "Mountain View",
      "reasoning_path": ["Alice → works_at → Google", "Google → founded_by → Larry Page/Sergey Brin", "Larry Page/Sergey Brin → lives_in → Mountain View"],
      "hops": 3
    }
  ]
}
```

## Dataset Size
- **Small**: 100 test cases (validation)
- **Medium**: 1,000 test cases (standard evaluation)
- **Large**: 10,000 test cases (comprehensive evaluation)

## Evaluation Metrics
- **Accuracy**: Percentage of correct answers
- **Latency**: Average response time
- **Hop Accuracy**: Success rate by hop count
- **Temporal Consistency**: Correct handling of time-based queries
