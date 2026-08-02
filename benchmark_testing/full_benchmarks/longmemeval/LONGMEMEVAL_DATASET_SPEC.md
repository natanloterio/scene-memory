# LongMemEval Benchmark Dataset Specification

## Dataset Structure
LongMemEval focuses on long-term retention, knowledge updates, and temporal reasoning over extended contexts.

## Core Test Areas

### 1. Information Retention
- Long-term fact recall (24h, 7d, 30d retention)
- Contextual memory persistence
- Interleaved conversation topics

### 2. Knowledge Updates
- Fact modification tracking
- Contradiction resolution
- Version history understanding

### 3. Temporal Reasoning
- Time-aware queries
- Event sequence understanding
- Temporal consistency maintenance

## Sample Dataset Format

```json
{
  "dataset_name": "LongMemEval_Complete",
  "version": "1.0",
  "test_cases": [
    {
      "id": "longmem_001",
      "initial_context": [
        {
          "timestamp": "2023-01-01T10:00:00Z",
          "text": "Project Phoenix started on January 1, 2023 with a budget of $2M",
          "triples": [
            ["Project Phoenix", "started", "2023-01-01"],
            ["Project Phoenix", "budget", "$2M"]
          ]
        }
      ],
      "updates": [
        {
          "timestamp": "2023-03-15T14:30:00Z",
          "text": "Project Phoenix budget was increased to $3M due to scope expansion",
          "triples": [
            ["Project Phoenix", "budget", "$3M"],
            ["Project Phoenix", "reason", "scope expansion"]
          ]
        },
        {
          "timestamp": "2023-06-20T09:15:00Z", 
          "text": "Project Phoenix was completed on June 20, 2023 with final cost of $2.8M",
          "triples": [
            ["Project Phoenix", "completed", "2023-06-20"],
            ["Project Phoenix", "final_cost", "$2.8M"]
          ]
        }
      ],
      "queries": [
        {
          "query": "What was the final budget of Project Phoenix?",
          "expected_answer": "$3M",
          "time_reference": "2023-12-01T00:00:00Z",
          "category": "updated_fact"
        },
        {
          "query": "When was Project Phoenix completed?",
          "expected_answer": "June 20, 2023",
          "time_reference": "2023-12-01T00:00:00Z", 
          "category": "temporal_fact"
        }
      ]
    }
  ]
}
```

## Dataset Size
- **Small**: 50 test cases (validation)
- **Medium**: 500 test cases (standard evaluation)
- **Large**: 5,000 test cases (comprehensive evaluation)

## Evaluation Metrics
- **Retention Score**: Percentage of facts correctly recalled
- **Update Accuracy**: Correct handling of fact modifications
- **Temporal Consistency**: Time-aware query accuracy
- **Decay Resistance**: Performance over time intervals
