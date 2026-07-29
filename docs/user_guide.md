# User Guide for Scene Memory Indexing System

## Overview

This document provides a comprehensive guide for users of the scene memory indexing system. It covers system capabilities, query syntax, best practices, and troubleshooting tips to help users effectively utilize the enhanced indexing features.

## System Capabilities

### 1. Enhanced Query Processing

#### Exact Match Queries
The system maintains full backward compatibility with exact match queries based on canonical (subject, relation) pairs. These queries continue to provide O(1) lookup performance.

Example:
```
What is the birth_date of John Smith?
```

#### Spatial Queries
The system now supports spatial queries that can leverage R-tree indexing for efficient geographic or spatial data retrieval.

Example:
```
Find all restaurants within 5km of lat=40.7128, lon=-74.0060
```

#### Semantic Similarity Queries
The system can process queries that rely on semantic similarity using HNSW graph-based approximate nearest neighbor search.

Example:
```
Find facts similar to "the company's founding principles"
```

#### Hybrid Queries
The system can process complex queries that combine exact matching, spatial constraints, and semantic similarity in a single query.

Example:
```
Find restaurants near Times Square that serve Italian food and have good reviews
```

### 2. Multi-Hop Traversal

#### Enhanced Chain Traversal
The chain traversal mechanism now incorporates spatial awareness and semantic similarity to improve slot selection during multi-hop queries.

Example:
```
Who is the CEO of the company that John Smith founded?
```

#### Improved Walk Traversal
The walk traversal mechanism now uses semantic similarity scoring to better evaluate path relevance.

Example:
```
How is John Smith related to the company's founding?
```

### 3. Advanced Filtering

#### Contextual Filtering During Traversal
The system implements filtering during traversal, similar to Qdrant's approach, allowing for early pruning of irrelevant paths.

Example:
```
Find all employees of the company who joined after 2020 and work in the engineering department
```

#### Complex Filter Expressions
The system supports complex filter expressions that can combine multiple conditions.

Example:
```
Find products that cost between $50 and $100, are in stock, and have a rating above 4 stars
```

## Query Syntax and Examples

### 1. Basic Query Syntax

#### Simple Fact Queries
```
What is the [relation] of [subject]?
Example: What is the birth_date of John Smith?
```

#### Multi-Hop Queries
```
Who is the [relation] of the [entity] that [condition]?
Example: Who is the CEO of the company that John Smith founded?
```

### 2. Spatial Query Syntax

#### Point-Based Queries
```
Find [object_type] near [latitude], [longitude]
Example: Find restaurants near 40.7128, -74.0060
```

#### Range-Based Queries
```
Find [object_type] within [distance] of [latitude], [longitude]
Example: Find all parks within 5km of 40.7128, -74.0060
```

#### Bounding Box Queries
```
Find [object_type] within [min_lat], [min_lon] and [max_lat], [max_lon]
Example: Find hotels within 40.7000, -74.0200 and 40.7500, -73.9800
```

### 3. Semantic Query Syntax

#### Similarity-Based Queries
```
Find facts similar to "[query_text]"
Example: Find facts similar to "the company's founding principles"
```

#### Contextual Similarity Queries
```
Find [object_type] similar to "[reference_text]" in the context of [context]
Example: Find documents similar to "project requirements" in the context of software development
```

### 4. Hybrid Query Syntax

#### Combined Exact and Spatial Queries
```
Find [relation] of [subject] near [location]
Example: Find the address of John Smith's office near Times Square
```

#### Combined Exact and Semantic Queries
```
Find [relation] of [subject] similar to "[reference]"
Example: Find projects of the company similar to "mobile app development"
```

#### Complex Multi-Constraint Queries
```
Find [object_type] where [condition1] and [condition2] and [condition3]
Example: Find employees who work in the engineering department and joined after 2020 and have a performance rating above 4
```

## Best Practices

### 1. Query Formulation

#### Be Specific
When possible, formulate queries that are as specific as possible to leverage exact matching capabilities:
```
Good: What is the birth_date of John Smith who was born in 1980?
Better: What is the birth_date of John Smith (ID: 12345)?
```

#### Use Contextual Information
Include contextual information that can help the system better understand your intent:
```
Good: Find restaurants that serve Italian food
Better: Find restaurants near Times Square that serve authentic Italian food
```

#### Combine Multiple Constraints
When you have multiple pieces of information, combine them in your query:
```
Good: Find the CEO of the company
Better: Find the CEO of the technology company founded in 2010 in San Francisco
```

### 2. Working with Multi-Hop Queries

#### Break Down Complex Queries
For very complex multi-hop queries, consider breaking them down into simpler steps:
```
Instead of: Who is the spouse of the CEO of the company that John Smith founded?
Consider: 
1. Which company did John Smith found?
2. Who is the CEO of that company?
3. Who is the spouse of that CEO?
```

#### Provide Intermediate Context
When possible, provide context that can help with intermediate steps:
```
Good: Who is the CEO of the company?
Better: Who is the CEO of the technology company founded by John Smith?
```

### 3. Leveraging Spatial Queries

#### Specify Location Clearly
When using spatial queries, be as specific as possible about locations:
```
Good: Find restaurants near Times Square
Better: Find restaurants within 1km of Times Square, New York
```

#### Use Appropriate Distance Units
Specify distance units when relevant:
```
Good: Find parks within 5 of my location
Better: Find parks within 5 kilometers of my location
```

### 4. Utilizing Semantic Similarity

#### Use Representative Examples
When using semantic queries, provide representative examples:
```
Good: Find similar documents
Better: Find documents similar to "project requirements specification v2.1"
```

#### Specify Context When Relevant
Include context to help the system understand the domain:
```
Good: Find similar products
Better: Find software products similar to "project management tool" in the context of team collaboration
```

## Troubleshooting Common Issues

### 1. No Results Found

#### Check Query Specificity
If you're getting no results, try making your query more specific:
```
Issue: Find restaurants
Solution: Find Italian restaurants in downtown San Francisco
```

#### Verify Entity Names
Ensure that entity names match exactly what's in the system:
```
Issue: What is the birth_date of Jon Smith?
Solution: What is the birth_date of John Smith?
```

#### Try Alternative Formulations
If one formulation doesn't work, try rephrasing:
```
Issue: Find the CEO of the company
Solution: Who is the CEO of the company founded by John Smith?
```

### 2. Irrelevant Results

#### Add More Constraints
If you're getting irrelevant results, add more specific constraints:
```
Issue: Find restaurants
Solution: Find highly-rated Italian restaurants in downtown San Francisco
```

#### Use Spatial Constraints
For location-based queries, add spatial constraints:
```
Issue: Find hotels
Solution: Find hotels within 1km of the conference center
```

#### Specify Time Constraints
For time-sensitive queries, add temporal constraints:
```
Issue: Find employees
Solution: Find employees who joined after 2020
```

### 3. Slow Query Performance

#### Simplify Complex Queries
If queries are taking too long, try simplifying them:
```
Issue: Find employees with specific skills in specific departments who joined after a certain date
Solution: First find employees with specific skills, then filter by department, then by date
```

#### Use Exact Matching When Possible
For queries where exact matching is sufficient, prefer exact matching over semantic similarity:
```
Issue: Find the birth_date of John Smith using semantic search
Solution: What is the birth_date of John Smith?
```

#### Limit Result Sets
When appropriate, limit the number of results:
```
Issue: Find all restaurants in the city
Solution: Find the top 10 highly-rated restaurants in the city
```

## Advanced Features

### 1. Custom Metadata Filtering

#### Date Range Filtering
```
Find projects with start_date between 2020-01-01 and 2022-12-31
```

#### Numerical Range Filtering
```
Find products with price between 50 and 100
```

#### Set Membership Filtering
```
Find employees in departments [engineering, marketing, sales]
```

### 2. Complex Query Composition

#### Nested Conditions
```
Find employees who (work in engineering or marketing) and (joined after 2020) and (have rating > 4)
```

#### Multi-Constraint Spatial Queries
```
Find restaurants within 5km of Times Square that serve Italian or Mexican food and have rating > 4
```

### 3. Query Optimization Tips

#### Use Canonical Forms
When possible, use canonical forms of entity names:
```
Good: John Smith
Better: John Smith (Employee ID: 12345)
```

#### Leverage Known Relationships
Use known relationships to guide the system:
```
Good: Find the CEO
Better: Find the CEO of the company founded by John Smith
```

#### Combine Multiple Query Types
Combine exact matching, spatial, and semantic queries for best results:
```
Find highly-rated Italian restaurants within 2km of Times Square that are similar to "fine dining experience"
```

## System Limitations

### 1. Query Complexity
- Maximum multi-hop traversal depth: 4 hops
- Maximum spatial query complexity: Depends on index size
- Maximum semantic similarity search: Limited by available embeddings

### 2. Data Requirements
- Spatial queries require geographic coordinates
- Semantic queries require text embeddings
- Complex filters require properly structured metadata

### 3. Performance Considerations
- Very complex queries may take longer to process
- Large result sets may be truncated
- Concurrent heavy usage may impact performance

## Getting Help

### 1. Documentation
- Refer to this user guide for comprehensive information
- Check the technical documentation for detailed system information
- Review the API documentation for programmatic access

### 2. Support Channels
- Contact system administrators for technical issues
- Use the feedback system to report problems or suggest improvements
- Join the user community for peer support

### 3. Training Resources
- Attend training sessions for advanced features
- Review tutorial materials for best practices
- Participate in workshops for hands-on learning

## Conclusion

This user guide provides comprehensive information for effectively using the scene memory indexing system. By following the best practices and understanding the system capabilities, users can maximize the value they get from the system. Regular updates to this guide will ensure it remains current with system enhancements and new features.

For the latest information and updates, please refer to the official documentation and contact the support team for any questions or issues.