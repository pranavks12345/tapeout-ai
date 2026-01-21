"""
🔥 RTL-AUTOPILOT NEO4J KNOWLEDGE GRAPH LOADER 🔥

Loads the golden scraped dataset into Neo4j with:
✅ Error Pattern nodes with full metadata
✅ Stack Overflow Q&A nodes
✅ GitHub Fix nodes
✅ Design Pattern nodes
✅ Relationships between similar errors
✅ Full-text search indexes
✅ Vector similarity indexes (future)
✅ Proper constraints and indexes

Author: Pranav & Sriya
Date: January 21, 2026
"""

import json
import os
from typing import Dict, List, Optional
from neo4j import GraphDatabase
import hashlib
import re
from datetime import datetime

# ============================================================
# CONFIGURATION
# ============================================================

CONFIG = {
    # Neo4j connection
    "neo4j_uri": "neo4j+s://e2321ce5.databases.neo4j.io",
    "neo4j_user": "neo4j",
    "neo4j_password": "cXPYVRNiyj74elf2hZ2hBMX1uyVUzwbDFZSg-VLGayM",  # Change this!
    
    # Data paths
    "data_dir": "scraped_knowledge_golden",
    "error_patterns_file": "error_patterns.json",
    "stackoverflow_file": "stackoverflow_qa.json",
    "github_fixes_file": "github_fixes.json",
    "design_patterns_file": "design_patterns.json",
    
    # Batch size for bulk imports
    "batch_size": 500,
    
    # Similarity threshold for linking errors
    "similarity_threshold": 0.7,
}


# ============================================================
# NEO4J LOADER
# ============================================================

class Neo4jKnowledgeGraphLoader:
    """Loads scraped knowledge into Neo4j graph database"""
    
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.stats = {
            "errors_loaded": 0,
            "stackoverflow_loaded": 0,
            "github_fixes_loaded": 0,
            "design_patterns_loaded": 0,
            "relationships_created": 0,
        }
    
    def close(self):
        self.driver.close()
    
    # ========== SCHEMA CREATION ==========
    
    def create_schema(self):
        """Create indexes, constraints, and full-text search"""
        print("\n📐 Creating Neo4j schema...")
        
        with self.driver.session() as session:
            # Constraints (unique identifiers)
            constraints = [
                "CREATE CONSTRAINT error_id_unique IF NOT EXISTS FOR (e:ErrorPattern) REQUIRE e.error_id IS UNIQUE",
                "CREATE CONSTRAINT qa_id_unique IF NOT EXISTS FOR (q:StackOverflowQA) REQUIRE q.question_id IS UNIQUE",
                "CREATE CONSTRAINT fix_hash_unique IF NOT EXISTS FOR (f:GitHubFix) REQUIRE f.hash IS UNIQUE",
                "CREATE CONSTRAINT design_id_unique IF NOT EXISTS FOR (d:DesignPattern) REQUIRE d.pattern_id IS UNIQUE",
            ]
            
            for constraint in constraints:
                try:
                    session.run(constraint)
                except Exception as e:
                    print(f"  ⚠️ Constraint exists or failed: {e}")
            
            # Indexes for fast lookups
            indexes = [
                "CREATE INDEX error_type_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.error_type)",
                "CREATE INDEX error_tool_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.tool)",
                "CREATE INDEX error_source_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.source)",
                "CREATE INDEX error_confidence_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.confidence)",
                "CREATE INDEX qa_votes_idx IF NOT EXISTS FOR (q:StackOverflowQA) ON (q.votes)",
                "CREATE INDEX fix_repo_idx IF NOT EXISTS FOR (f:GitHubFix) ON (f.repo)",
            ]
            
            for index in indexes:
                try:
                    session.run(index)
                except Exception as e:
                    print(f"  ⚠️ Index exists or failed: {e}")
            
            # Full-text search indexes
            fulltext_indexes = [
                """
                CREATE FULLTEXT INDEX error_message_search IF NOT EXISTS
                FOR (e:ErrorPattern)
                ON EACH [e.error_message, e.description, e.fix_description]
                """,
                """
                CREATE FULLTEXT INDEX stackoverflow_search IF NOT EXISTS
                FOR (q:StackOverflowQA)
                ON EACH [q.title, q.question_text, q.answer_text]
                """,
            ]
            
            for index in fulltext_indexes:
                try:
                    session.run(index)
                except Exception as e:
                    print(f"  ⚠️ Fulltext index exists or failed: {e}")
        
        print("  ✅ Schema created!")
    
    # ========== CLEAR DATABASE ==========
    
    def clear_database(self):
        """Clear all nodes and relationships"""
        print("\n🗑️  Clearing existing data...")
        
        with self.driver.session() as session:
            # Delete all nodes and relationships
            session.run("MATCH (n) DETACH DELETE n")
        
        print("  ✅ Database cleared!")
    
    # ========== LOAD ERROR PATTERNS ==========
    
    def load_error_patterns(self, errors: List[Dict]):
        """Load error patterns into Neo4j"""
        print(f"\n📥 Loading {len(errors)} error patterns...")
        
        with self.driver.session() as session:
            # Batch insert errors
            for i in range(0, len(errors), CONFIG["batch_size"]):
                batch = errors[i:i + CONFIG["batch_size"]]
                
                session.run("""
                    UNWIND $errors AS error
                    CREATE (e:ErrorPattern {
                        error_id: error.error_id,
                        error_type: error.error_type,
                        tool: error.tool,
                        error_regex: error.error_regex,
                        error_message: error.error_message,
                        description: error.description,
                        fix_description: error.fix_description,
                        fix_example_before: error.fix_example_before,
                        fix_example_after: error.fix_example_after,
                        source: error.source,
                        confidence: toFloat(error.confidence),
                        frequency: toInteger(error.frequency),
                        tags: error.tags,
                        hash: error.hash,
                        classification_pass: toInteger(error.classification_pass),
                        fix_generation_pass: toInteger(error.fix_generation_pass),
                        created_at: datetime()
                    })
                """, errors=batch)
                
                self.stats["errors_loaded"] += len(batch)
                if (i + CONFIG["batch_size"]) % 1000 == 0:
                    print(f"  ... {self.stats['errors_loaded']} loaded")
        
        print(f"  ✅ Loaded {self.stats['errors_loaded']} error patterns!")
    
    # ========== LOAD STACK OVERFLOW ==========
    
    def load_stackoverflow(self, qa_list: List[Dict]):
        """Load Stack Overflow Q&A into Neo4j"""
        print(f"\n📥 Loading {len(qa_list)} Stack Overflow Q&A...")
        
        with self.driver.session() as session:
            for i in range(0, len(qa_list), CONFIG["batch_size"]):
                batch = qa_list[i:i + CONFIG["batch_size"]]
                
                session.run("""
                    UNWIND $qa_list AS qa
                    CREATE (q:StackOverflowQA {
                        question_id: toInteger(qa.question_id),
                        title: qa.title,
                        question_text: qa.question_text,
                        error_message: qa.error_message,
                        answer_text: qa.answer_text,
                        fix_description: qa.fix_description,
                        votes: toInteger(qa.votes),
                        url: qa.url,
                        error_type: qa.error_type,
                        tags: qa.tags,
                        created_at: datetime()
                    })
                """, qa_list=batch)
                
                self.stats["stackoverflow_loaded"] += len(batch)
        
        print(f"  ✅ Loaded {self.stats['stackoverflow_loaded']} Q&A!")
    
    # ========== LOAD GITHUB FIXES ==========
    
    def load_github_fixes(self, fixes: List[Dict]):
        """Load GitHub fixes into Neo4j"""
        print(f"\n📥 Loading {len(fixes)} GitHub fixes...")
        
        # Add hash to each fix for uniqueness
        for fix in fixes:
            fix['hash'] = hashlib.md5(f"{fix['repo']}:{fix['commit_hash']}".encode()).hexdigest()[:12]
        
        with self.driver.session() as session:
            for i in range(0, len(fixes), CONFIG["batch_size"]):
                batch = fixes[i:i + CONFIG["batch_size"]]
                
                session.run("""
                    UNWIND $fixes AS fix
                    CREATE (f:GitHubFix {
                        hash: fix.hash,
                        repo: fix.repo,
                        commit_hash: fix.commit_hash,
                        commit_message: fix.commit_message,
                        file_path: fix.file_path,
                        before_code: fix.before_code,
                        after_code: fix.after_code,
                        error_type: fix.error_type,
                        fix_description: fix.fix_description,
                        url: fix.url,
                        created_at: datetime()
                    })
                """, fixes=batch)
                
                self.stats["github_fixes_loaded"] += len(batch)
        
        print(f"  ✅ Loaded {self.stats['github_fixes_loaded']} GitHub fixes!")
    
    # ========== LOAD DESIGN PATTERNS ==========
    
    def load_design_patterns(self, patterns: List[Dict]):
        """Load design patterns into Neo4j"""
        print(f"\n📥 Loading {len(patterns)} design patterns...")
        
        with self.driver.session() as session:
            session.run("""
                UNWIND $patterns AS pattern
                CREATE (d:DesignPattern {
                    pattern_id: pattern.pattern_id,
                    name: pattern.name,
                    description: pattern.description,
                    detection_signals: pattern.detection_signals,
                    detection_keywords: pattern.detection_keywords,
                    template_code: pattern.template_code,
                    common_bugs: pattern.common_bugs,
                    source: pattern.source,
                    created_at: datetime()
                })
            """, patterns=patterns)
            
            self.stats["design_patterns_loaded"] = len(patterns)
        
        print(f"  ✅ Loaded {self.stats['design_patterns_loaded']} design patterns!")
    
    # ========== CREATE HUB NODES ==========
    
    def create_hub_nodes(self):
        """Create hub nodes for Tools, Sources, and ErrorTypes"""
        print("\n🌟 Creating hub nodes...")
        
        with self.driver.session() as session:
            # Create Tool hub nodes
            print("  📌 Creating Tool hubs...")
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.tool IS NOT NULL AND e.tool <> ''
                WITH DISTINCT e.tool as tool_name
                CREATE (t:Tool {name: tool_name, created_at: datetime()})
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} Tool nodes")
            
            # Link errors to tools
            result = session.run("""
                MATCH (e:ErrorPattern), (t:Tool)
                WHERE e.tool = t.name
                CREATE (e)-[:FROM_TOOL]->(t)
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} FROM_TOOL links")
            
            # Create Source hub nodes
            print("  📌 Creating Source hubs...")
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.source IS NOT NULL AND e.source <> ''
                WITH DISTINCT e.source as source_name
                CREATE (s:Source {name: source_name, created_at: datetime()})
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} Source nodes")
            
            # Link errors to sources
            result = session.run("""
                MATCH (e:ErrorPattern), (s:Source)
                WHERE e.source = s.name
                CREATE (e)-[:FROM_SOURCE]->(s)
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} FROM_SOURCE links")
            
            # Create ErrorType hub nodes
            print("  📌 Creating ErrorType hubs...")
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.error_type IS NOT NULL
                WITH DISTINCT e.error_type as type_name, 
                     count(*) as error_count,
                     avg(e.confidence) as avg_confidence
                CREATE (et:ErrorType {
                    name: type_name,
                    error_count: error_count,
                    avg_confidence: avg_confidence,
                    created_at: datetime()
                })
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} ErrorType nodes")
            
            # Link errors to error types
            result = session.run("""
                MATCH (e:ErrorPattern), (et:ErrorType)
                WHERE e.error_type = et.name
                CREATE (e)-[:IS_TYPE]->(et)
                RETURN count(*) as count
            """)
            print(f"    ✅ Created {result.single()['count']} IS_TYPE links")
    
    # ========== CREATE RELATIONSHIPS ==========
    
    def create_relationships(self):
        """Create smart relationships between nodes"""
        print("\n🔗 Creating relationships...")
        
        with self.driver.session() as session:
            # 1. High-quality similar errors (same type + high confidence)
            print("  📌 Linking high-quality similar errors...")
            result = session.run("""
                MATCH (e1:ErrorPattern)-[:IS_TYPE]->(et:ErrorType)<-[:IS_TYPE]-(e2:ErrorPattern)
                WHERE e1.confidence >= 0.8
                  AND e2.confidence >= 0.8
                  AND e1.error_id < e2.error_id
                  AND et.name <> 'UNKNOWN'
                WITH e1, e2 LIMIT 5000
                CREATE (e1)-[:HIGH_QUALITY_SIMILAR {confidence_avg: (e1.confidence + e2.confidence) / 2}]->(e2)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} HIGH_QUALITY_SIMILAR links")
            self.stats["relationships_created"] += count
            
            # 2. Same tool + same type (very similar errors)
            print("  📌 Linking same-tool, same-type errors...")
            result = session.run("""
                MATCH (e1:ErrorPattern)-[:FROM_TOOL]->(t:Tool)<-[:FROM_TOOL]-(e2:ErrorPattern)
                WHERE e1.error_type = e2.error_type
                  AND e1.error_id < e2.error_id
                  AND e1.error_type <> 'UNKNOWN'
                WITH e1, e2, t LIMIT 3000
                CREATE (e1)-[:TOOL_SPECIFIC_SIMILAR {tool: t.name}]->(e2)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} TOOL_SPECIFIC_SIMILAR links")
            self.stats["relationships_created"] += count
            
            # 3. Manual patterns as "gold standard" - link to similar scraped errors
            print("  📌 Linking manual patterns to scraped errors...")
            result = session.run("""
                MATCH (manual:ErrorPattern)-[:FROM_SOURCE]->(s:Source)
                WHERE s.name = 'manual'
                MATCH (scraped:ErrorPattern)-[:IS_TYPE]->(et:ErrorType)
                WHERE manual.error_type = et.name
                  AND scraped.source <> 'manual'
                WITH manual, scraped LIMIT 2000
                CREATE (scraped)-[:REFERENCE_PATTERN]->(manual)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} REFERENCE_PATTERN links")
            self.stats["relationships_created"] += count
            
            # 4. Link SO Q&A to ErrorType hubs
            print("  📌 Linking Stack Overflow to ErrorTypes...")
            result = session.run("""
                MATCH (q:StackOverflowQA), (et:ErrorType)
                WHERE q.error_type = et.name
                  AND q.error_type <> 'UNKNOWN'
                CREATE (q)-[:ANSWERS_TYPE]->(et)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} ANSWERS_TYPE links")
            self.stats["relationships_created"] += count
            
            # 5. Link GitHub fixes to ErrorType hubs
            print("  📌 Linking GitHub fixes to ErrorTypes...")
            result = session.run("""
                MATCH (f:GitHubFix), (et:ErrorType)
                WHERE f.error_type = et.name
                  AND f.error_type <> 'UNKNOWN'
                CREATE (f)-[:FIXES_TYPE]->(et)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} FIXES_TYPE links")
            self.stats["relationships_created"] += count
            
            # 6. Create "similar fix pattern" relationships
            print("  📌 Linking similar fix patterns...")
            result = session.run("""
                MATCH (e1:ErrorPattern), (e2:ErrorPattern)
                WHERE e1.fix_example_before IS NOT NULL
                  AND e2.fix_example_before IS NOT NULL
                  AND e1.error_id < e2.error_id
                  AND e1.error_type = e2.error_type
                  // Only link if fix descriptions are similar (both mention same keywords)
                  AND (
                    (e1.fix_description CONTAINS 'reg' AND e2.fix_description CONTAINS 'reg')
                    OR (e1.fix_description CONTAINS 'wire' AND e2.fix_description CONTAINS 'wire')
                    OR (e1.fix_description CONTAINS 'assign' AND e2.fix_description CONTAINS 'assign')
                    OR (e1.fix_description CONTAINS 'always' AND e2.fix_description CONTAINS 'always')
                  )
                WITH e1, e2 LIMIT 1000
                CREATE (e1)-[:SIMILAR_FIX_PATTERN]->(e2)
                RETURN count(*) as count
            """)
            count = result.single()["count"]
            print(f"    ✅ Created {count} SIMILAR_FIX_PATTERN links")
            self.stats["relationships_created"] += count
        
        print(f"  ✅ Total relationships: {self.stats['relationships_created']}")
    
    # ========== CREATE TAG RELATIONSHIPS ==========
    
    def create_tag_relationships(self):
        """Create Tag nodes and link them to errors"""
        print("\n🏷️  Creating tag relationships...")
        
        with self.driver.session() as session:
            # Extract unique tags from errors
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE size(e.tags) > 0
                UNWIND e.tags AS tag
                WITH DISTINCT tag
                CREATE (t:Tag {name: tag, created_at: datetime()})
                RETURN count(*) as count
            """)
            tag_count = result.single()["count"]
            print(f"  ✅ Created {tag_count} Tag nodes")
            
            # Link errors to tags
            result = session.run("""
                MATCH (e:ErrorPattern), (t:Tag)
                WHERE t.name IN e.tags
                CREATE (e)-[:HAS_TAG]->(t)
                RETURN count(*) as count
            """)
            link_count = result.single()["count"]
            print(f"  ✅ Created {link_count} HAS_TAG relationships")
            
            self.stats["relationships_created"] += link_count
    
    # ========== VERIFICATION QUERIES ==========
    
    def verify_data(self):
        """Run verification queries to check data quality"""
        print("\n✅ Verifying loaded data...")
        
        with self.driver.session() as session:
            # Count nodes
            result = session.run("""
                MATCH (e:ErrorPattern) RETURN count(e) as count
            """)
            error_count = result.single()["count"]
            print(f"  📊 ErrorPattern nodes: {error_count}")
            
            result = session.run("""
                MATCH (q:StackOverflowQA) RETURN count(q) as count
            """)
            qa_count = result.single()["count"]
            print(f"  📊 StackOverflowQA nodes: {qa_count}")
            
            result = session.run("""
                MATCH (f:GitHubFix) RETURN count(f) as count
            """)
            fix_count = result.single()["count"]
            print(f"  📊 GitHubFix nodes: {fix_count}")
            
            result = session.run("""
                MATCH (d:DesignPattern) RETURN count(d) as count
            """)
            design_count = result.single()["count"]
            print(f"  📊 DesignPattern nodes: {design_count}")
            
            result = session.run("""
                MATCH (t:Tag) RETURN count(t) as count
            """)
            tag_count = result.single()["count"]
            print(f"  📊 Tag nodes: {tag_count}")
            
            # Count relationships
            result = session.run("""
                MATCH ()-[r]->() RETURN count(r) as count
            """)
            rel_count = result.single()["count"]
            print(f"  📊 Total relationships: {rel_count}")
            
            # Check error type distribution
            print(f"\n  📊 Error type distribution:")
            result = session.run("""
                MATCH (e:ErrorPattern)
                RETURN e.error_type as type, count(*) as count
                ORDER BY count DESC
                LIMIT 10
            """)
            for record in result:
                print(f"    {record['type']:20} {record['count']:5}")
            
            # Check fix coverage
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.fix_description IS NOT NULL AND e.fix_description <> ''
                RETURN count(*) as with_fix
            """)
            with_fix = result.single()["with_fix"]
            print(f"\n  📊 Errors with fix descriptions: {with_fix}/{error_count} ({100*with_fix/error_count:.1f}%)")
            
            # Check high-confidence errors
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.confidence >= 0.8
                RETURN count(*) as high_conf
            """)
            high_conf = result.single()["high_conf"]
            print(f"  📊 High-confidence errors (≥0.8): {high_conf}/{error_count} ({100*high_conf/error_count:.1f}%)")
    
    # ========== EXAMPLE QUERIES ==========
    
    def show_example_queries(self):
        """Show example queries for the healing agent"""
        print("\n" + "="*70)
        print("🔍 EXAMPLE QUERIES FOR HEALING AGENT")
        print("="*70)
        
        examples = [
            {
                "name": "Find best fix for error (via ErrorType hub)",
                "query": """
// Find high-quality fixes for a specific error type
MATCH (e:ErrorPattern)-[:IS_TYPE]->(et:ErrorType {name: 'SYNTAX'})
WHERE e.confidence >= 0.8
  AND e.fix_description IS NOT NULL
RETURN e.error_message, e.fix_description, 
       e.fix_example_before, e.fix_example_after, 
       e.confidence
ORDER BY e.confidence DESC, e.frequency DESC
LIMIT 5
                """,
            },
            {
                "name": "Find manual gold-standard patterns",
                "query": """
// Get the curated manual patterns (highest quality)
MATCH (e:ErrorPattern)-[:FROM_SOURCE]->(s:Source {name: 'manual'})
RETURN e.error_type, e.error_message, 
       e.fix_description, e.fix_example_before, e.fix_example_after
ORDER BY e.confidence DESC
                """,
            },
            {
                "name": "Find all resources for an error type",
                "query": """
// Get error patterns, SO answers, and GitHub fixes for one type
MATCH (et:ErrorType {name: 'BLKSEQ'})
OPTIONAL MATCH (et)<-[:IS_TYPE]-(e:ErrorPattern)
OPTIONAL MATCH (et)<-[:ANSWERS_TYPE]-(q:StackOverflowQA)
OPTIONAL MATCH (et)<-[:FIXES_TYPE]-(f:GitHubFix)
RETURN et.name, 
       collect(DISTINCT e.fix_description)[0..3] as error_fixes,
       collect(DISTINCT q.url)[0..2] as so_urls,
       collect(DISTINCT f.url)[0..2] as github_urls
                """,
            },
            {
                "name": "Find similar errors via tool",
                "query": """
// Find other errors from same tool (tool-specific patterns)
MATCH (e:ErrorPattern {error_id: 'IVERILOG_0001'})-[:FROM_TOOL]->(t:Tool)
MATCH (similar:ErrorPattern)-[:FROM_TOOL]->(t)
WHERE similar.error_id <> e.error_id
  AND similar.fix_description IS NOT NULL
RETURN similar.error_message, similar.fix_description
LIMIT 5
                """,
            },
            {
                "name": "Find similar fix patterns",
                "query": """
// Find errors with similar fixes
MATCH (e:ErrorPattern {error_id: 'MANUAL_001'})-[:SIMILAR_FIX_PATTERN]-(similar)
RETURN similar.error_message, similar.fix_description,
       similar.fix_example_before, similar.fix_example_after
                """,
            },
            {
                "name": "Get gold standard reference for scraped error",
                "query": """
// Find manual pattern that this error references
MATCH (e:ErrorPattern {error_id: 'YOSYS_0042'})-[:REFERENCE_PATTERN]->(manual)
RETURN manual.error_message, manual.fix_description,
       manual.fix_example_before, manual.fix_example_after,
       manual.confidence
                """,
            },
            {
                "name": "Full-text search",
                "query": """
// Search for errors by keywords
CALL db.index.fulltext.queryNodes('error_message_search', 
  'blocking assignment') YIELD node, score
RETURN node.error_message, node.fix_description, score
ORDER BY score DESC
LIMIT 5
                """,
            },
            {
                "name": "Multi-hop traversal for comprehensive fix",
                "query": """
// Get error + similar errors + SO answers + GitHub fixes
MATCH (e:ErrorPattern {error_type: 'WIDTH_MISMATCH'})
WHERE e.confidence >= 0.7
OPTIONAL MATCH (e)-[:HIGH_QUALITY_SIMILAR]-(similar)
OPTIONAL MATCH (e)-[:IS_TYPE]->(et:ErrorType)<-[:ANSWERS_TYPE]-(q:StackOverflowQA)
OPTIONAL MATCH (et)<-[:FIXES_TYPE]-(f:GitHubFix)
RETURN e.fix_description as primary_fix,
       collect(DISTINCT similar.fix_description)[0..2] as similar_fixes,
       collect(DISTINCT q.answer_text)[0..1] as so_answers,
       collect(DISTINCT f.fix_description)[0..1] as github_fixes
LIMIT 1
                """,
            },
        ]
        
        for i, example in enumerate(examples, 1):
            print(f"\n{i}. {example['name']}:")
            print(f"```cypher")
            print(example['query'].strip())
            print(f"```")
        
        print("\n" + "="*70)


# ============================================================
# MAIN LOADER
# ============================================================

def main():
    print("="*70)
    print("🔥 RTL-AUTOPILOT NEO4J KNOWLEDGE GRAPH LOADER 🔥")
    print("="*70)
    
    # Load data files
    print("\n📂 Loading data files...")
    
    data_dir = CONFIG["data_dir"]
    
    with open(os.path.join(data_dir, CONFIG["error_patterns_file"]), 'r') as f:
        errors = json.load(f)
    print(f"  ✅ Loaded {len(errors)} error patterns")
    
    with open(os.path.join(data_dir, CONFIG["stackoverflow_file"]), 'r') as f:
        stackoverflow = json.load(f)
    print(f"  ✅ Loaded {len(stackoverflow)} Stack Overflow Q&A")
    
    with open(os.path.join(data_dir, CONFIG["github_fixes_file"]), 'r') as f:
        github_fixes = json.load(f)
    print(f"  ✅ Loaded {len(github_fixes)} GitHub fixes")
    
    with open(os.path.join(data_dir, CONFIG["design_patterns_file"]), 'r') as f:
        design_patterns = json.load(f)
    print(f"  ✅ Loaded {len(design_patterns)} design patterns")
    
    # Get Neo4j credentials
    print("\n🔐 Neo4j Connection:")
    print(f"  URI: {CONFIG['neo4j_uri']}")
    print(f"  User: {CONFIG['neo4j_user']}")
    
    # Ask for password if default
    if CONFIG["neo4j_password"] == "password":
        import getpass
        password = getpass.getpass("  Enter Neo4j password: ")
    else:
        password = CONFIG["neo4j_password"]
    
    # Initialize loader
    loader = Neo4jKnowledgeGraphLoader(
        CONFIG["neo4j_uri"],
        CONFIG["neo4j_user"],
        password
    )
    
    try:
        # Clear existing data
        response = input("\n⚠️  Clear existing Neo4j data? (yes/no): ")
        if response.lower() == 'yes':
            loader.clear_database()
        
        # Create schema
        loader.create_schema()
        
        # Load data
        loader.load_error_patterns(errors)
        loader.load_stackoverflow(stackoverflow)
        loader.load_github_fixes(github_fixes)
        loader.load_design_patterns(design_patterns)
        
        # Create hub nodes
        loader.create_hub_nodes()
        
        # Create relationships
        loader.create_relationships()
        loader.create_tag_relationships()
        
        # Verify
        loader.verify_data()
        
        # Show example queries
        loader.show_example_queries()
        
        # Print stats
        print("\n" + "="*70)
        print("🎉 KNOWLEDGE GRAPH LOADED SUCCESSFULLY!")
        print("="*70)
        print(f"\n📊 FINAL STATS:")
        print(f"  Error patterns:     {loader.stats['errors_loaded']:,}")
        print(f"  Stack Overflow Q&A: {loader.stats['stackoverflow_loaded']:,}")
        print(f"  GitHub fixes:       {loader.stats['github_fixes_loaded']:,}")
        print(f"  Design patterns:    {loader.stats['design_patterns_loaded']:,}")
        print(f"  Relationships:      {loader.stats['relationships_created']:,}")
        
        print(f"\n✅ Neo4j Browser: http://localhost:7474")
        print(f"✅ Ready for healing agent queries!")
        
    finally:
        loader.close()


if __name__ == "__main__":
    main()