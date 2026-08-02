# Benchmark Testing Execution Guide

## Overview
This guide provides step-by-step instructions for executing real benchmark tests to validate scene_memory performance.

## Prerequisites
1. Python 3.8 or higher
2. Git installed
3. At least 4GB free disk space
4. Internet connection for dependency installation

## Setup Instructions

### 1. Environment Preparation
```bash
# Navigate to project root
cd /media/loterio/workspace/workspace/research/scene-memory

# Create virtual environment
python3 -m venv benchmark_env

# Activate virtual environment
source benchmark_env/bin/activate

# Verify Python version
python --version
```

### 2. Dependency Installation
```bash
# Install core dependencies
pip install --upgrade pip
pip install numpy pandas scikit-learn

# Install vector database libraries
pip install faiss-cpu qdrant-client pinecone-client

# Install NLP libraries
pip install sentence-transformers transformers torch

# Install system monitoring tools
pip install memory-profiler psutil matplotlib seaborn

# Install testing frameworks
pip install pytest pytest-benchmark
```

### 3. Directory Structure Verification
```bash
# Verify benchmark directory structure
ls -la benchmark_testing/
# Expected output:
# baselines/
# datasets/
# locomo/
# longmemeval/
# memoryagentbench/
# results/
# scripts/
```

## Test Execution

### 1. Run Setup Script
```bash
# Make scripts executable
chmod +x benchmark_testing/scripts/*.py

# Run setup (if needed)
python3 benchmark_testing/scripts/setup_benchmarks.py
```

### 2. Execute Benchmark Tests
```bash
# Run all benchmark tests
python3 benchmark_testing/scripts/run_benchmark_tests.py
```

### 3. Monitor Execution
```bash
# Check results directory
ls -la benchmark_testing/results/

# View results
cat benchmark_testing/results/benchmark_results.json
```

## Expected Output

### Success Indicators
1. **No error messages** during execution
2. **Results files** generated in `benchmark_testing/results/`
3. **Performance metrics** recorded for each benchmark
4. **Completion message** indicating successful execution

### Sample Output
```
Setting up benchmark testing environment...
Creating virtual environment...
Installing dependencies...
Environment setup complete!
Running LoCoMo benchmark tests...
LoCoMo tests completed. Average latency: 0.123s
Running LongMemEval benchmark tests...
LongMemEval tests completed. Average latency: 0.045s
Running MemoryAgentBench tests...
MemoryAgentBench tests completed. Average latency: 0.078s
All benchmark tests completed!
Results saved to benchmark_testing/results/benchmark_results.json

=== BENCHMARK RESULTS SUMMARY ===
LoCoMo - Avg Latency: 0.123s
LongMemEval - Avg Latency: 0.045s
MemoryAgentBench - Avg Latency: 0.078s
```

## Troubleshooting

### Common Issues and Solutions

#### 1. Import Errors
```bash
# Error: ModuleNotFoundError: No module named 'scene_memory'
# Solution: Add project root to Python path
export PYTHONPATH=/media/loterio/workspace/workspace/research/scene-memory:$PYTHONPATH
```

#### 2. Permission Errors
```bash
# Error: Permission denied
# Solution: Fix permissions
chmod -R 755 benchmark_testing/
```

#### 3. Dependency Installation Failures
```bash
# Error: Failed to install packages
# Solution: Install system dependencies first
sudo apt-get update
sudo apt-get install python3-dev build-essential
```

#### 4. Memory Issues
```bash
# Error: Memory allocation failed
# Solution: Reduce test dataset size or increase swap space
```

## Baseline Implementation

### Implement Traditional RAG Baseline
```bash
# Create baseline directory
mkdir -p benchmark_testing/baselines/rag

# Implement RAG baseline (following BASELINE_IMPLEMENTATIONS.md)
# ... implementation code ...
```

### Implement Database Baseline
```bash
# Create database baseline directory
mkdir -p benchmark_testing/baselines/database

# Implement database baseline
# ... implementation code ...
```

### Implement Caching Baseline
```bash
# Create caching baseline directory
mkdir -p benchmark_testing/baselines/caching

# Implement caching baseline
# ... implementation code ...
```

## Results Analysis

### View Raw Results
```bash
# View benchmark results
cat benchmark_testing/results/benchmark_results.json | jq '.'

# View specific benchmark results
cat benchmark_testing/results/benchmark_results.json | jq '.locomo'
```

### Generate Reports
```bash
# Create analysis scripts
mkdir -p benchmark_testing/analysis

# Generate comparison reports
# ... analysis code ...
```

## Validation Checklist

Before considering benchmark execution complete, verify:

- [ ] All three benchmarks executed successfully
- [ ] Results files generated in JSON format
- [ ] Performance metrics recorded (latency, accuracy)
- [ ] No error messages in output
- [ ] Resource usage tracked
- [ ] Results are reproducible across multiple runs

## Next Steps

After successful execution:

1. **Implement baseline systems** using the provided specifications
2. **Run comparative tests** between scene_memory and baselines
3. **Analyze results** to validate performance improvements
4. **Generate comprehensive reports** with visualizations
5. **Document findings** and recommendations

## Support

For issues or questions:

1. Check the troubleshooting section above
2. Verify all prerequisites are met
3. Ensure all dependencies are properly installed
4. Confirm directory structure is correct
5. Contact the development team for persistent issues

This execution guide provides a complete workflow for running real benchmark tests to empirically validate scene_memory performance.
