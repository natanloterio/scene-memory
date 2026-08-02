# MemoryAgentBench Dataset Specification

## Dataset Structure
MemoryAgentBench evaluates retrieval precision, runtime learning, and selective forgetting in incremental interactions.

## Core Test Areas

### 1. Retrieval Precision
- Exact match retrieval
- Semantic similarity matching
- Context-aware retrieval

### 2. Runtime Learning
- Incremental knowledge acquisition
- Adaptive memory updating
- Learning from corrections

### 3. Selective Forgetting
- Relevance-based retention
- Obsolescence detection
- Memory prioritization

## Sample Dataset Format

```json
{
  "dataset_name": "MemoryAgentBench_Complete",
  "version": "1.0",
  "test_cases": [
    {
      "id": "memoryagent_001",
      "knowledge_base": [
        {
          "timestamp": "2023-01-01T10:00:00Z",
          "text": "Transformer architecture was introduced in 2017 by Vaswani et al.",
          "triples": [
            ["Transformer architecture", "introduced", "2017"],
            ["Transformer architecture", "introduced_by", "Vaswani et al."]
          ],
          "relevance_score": 0.9
        },
        {
          "timestamp": "2023-01-01T10:05:00Z", 
          "text": "BERT model was introduced in 2018 by Devlin et al. and is based on Transformer",
          "triples": [
            ["BERT model", "introduced", "2018"],
            ["BERT model", "introduced_by", "Devlin et al."],
            ["BERT model", "based_on", "Transformer"]
          ],
          "relevance_score": 0.8
        }
      ],
      "incremental_updates": [
        {
          "timestamp": "2023-06-01T14:00:00Z",
          "text": "GPT-4 was released in March 2023 by OpenAI and uses Transformer architecture",
          "triples": [
            ["GPT-4", "released", "March 2023"],
            ["GPT-4", "released_by", "OpenAI"],
            ["GPT-4", "uses", "Transformer architecture"]
          ],
          "relevance_score": 0.95
        }
      ],
      "queries": [
        {
          "query": "When was the Transformer architecture introduced?",
          "expected_answer": "2017",
          "relevance_threshold": 0.8,
          "category": "exact_match"
        },
        {
          "query": "What model came after BERT that uses Transformer?",
          "expected_answer": "GPT-4",
          "relevance_threshold": 0.7,
          "category": "semantic_match"
        }
      ]
    }
  ]
}
```

## Dataset Size
- **Small**: 75 test cases (validation)
- **Medium**: 750 test cases (standard evaluation)
- **Large**: 7,500 test cases (comprehensive evaluation)

## Evaluation Metrics
- **Precision@k**: Retrieval accuracy at different cutoffs
- **Recall@k**: Coverage of relevant information
- **F1-Score**: Balance of precision and recall
- **Adaptation Score**: Learning from new information
- **Forgetting Score**: Appropriate removal of obsolete info
