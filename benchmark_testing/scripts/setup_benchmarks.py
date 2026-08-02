#!/usr/bin/env python3
"""
Setup script for benchmark testing environment
"""

import os
import subprocess
import sys

def setup_environment():
    """Setup benchmark testing environment"""
    print("Setting up benchmark testing environment...")
    
    # Create virtual environment
    print("Creating virtual environment...")
    subprocess.run([sys.executable, "-m", "venv", "benchmark_env"])
    
    # Activate virtual environment and install dependencies
    print("Installing dependencies...")
    pip_install_cmd = [
        sys.executable, "-m", "pip", "install",
        "numpy", "pandas", "scikit-learn", "faiss-cpu",
        "qdrant-client", "pinecone-client",
        "sentence-transformers", "transformers", "torch",
        "memory-profiler", "psutil", "matplotlib", "seaborn"
    ]
    subprocess.run(pip_install_cmd)
    
    print("Environment setup complete!")

def create_directory_structure():
    """Create benchmark directory structure"""
    directories = [
        "benchmark_testing/locomo",
        "benchmark_testing/longmemeval", 
        "benchmark_testing/memoryagentbench",
        "benchmark_testing/results",
        "benchmark_testing/scripts",
        "benchmark_testing/baselines/rag",
        "benchmark_testing/baselines/database",
        "benchmark_testing/baselines/caching"
    ]
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        print(f"Created directory: {directory}")

def main():
    """Main setup function"""
    create_directory_structure()
    setup_environment()
    print("Benchmark testing environment ready!")

if __name__ == "__main__":
    main()
