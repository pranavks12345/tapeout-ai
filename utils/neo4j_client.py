"""
Neo4j Client for RTL-Autopilot Knowledge Graph
"""

from neo4j import GraphDatabase
from typing import List, Dict, Optional
import os
import re
import logging

# Suppress noisy neo4j driver logs (DNS resolution, connection retries)
logging.getLogger('neo4j').setLevel(logging.ERROR)
logging.getLogger('neo4j.io').setLevel(logging.ERROR)
logging.getLogger('neo4j.pool').setLevel(logging.ERROR)


class Neo4jKnowledgeGraph:
    """Client for querying the RTL-Autopilot knowledge graph"""
    
    def __init__(self):
        """Connect to Neo4j"""
        # Credentials come from the environment (see .env.example); never hardcode them.
        self.uri = os.environ.get("NEO4J_URI")
        self.user = os.environ.get("NEO4J_USER", "neo4j")
        self.password = os.environ.get("NEO4J_PASSWORD")
        if not self.uri or not self.password:
            raise RuntimeError("NEO4J_URI and NEO4J_PASSWORD must be set to use the knowledge graph")
        
        self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
    
    def close(self):
        """Close connection"""
        self.driver.close()
    
    def _sanitize_search_text(self, text: str) -> str:
        r"""
        Sanitize text for Lucene full-text search
        
        Lucene special characters: + - && || ! ( ) { } [ ] ^ " ~ * ? : \ /
        """
        # Remove or escape special characters
        special_chars = r'[+\-&|!(){}[\]^"~*?:\\\/]'
        sanitized = re.sub(special_chars, ' ', text)
        
        # Remove extra whitespace
        sanitized = ' '.join(sanitized.split())
        
        # If empty after sanitization, use a generic term
        if not sanitized.strip():
            sanitized = 'error'
        
        return sanitized
    
    def find_similar_errors(self, error_message: str, error_type: str = None, limit: int = 5) -> List[Dict]:
        """Find similar errors using full-text search"""
        
        # Sanitize search text
        search_text = self._sanitize_search_text(error_message)
        
        with self.driver.session() as session:
            result = session.run("""
                CALL db.index.fulltext.queryNodes('error_message_search', $search_text)
                YIELD node, score
                WHERE score > 0.5
                    AND node.confidence >= 0.7
                    AND ($err_type IS NULL OR node.error_type = $err_type)
                RETURN node.error_id as error_id,
                       node.error_type as error_type,
                       node.error_message as error_message,
                       node.fix_description as fix_description,
                       node.fix_example_before as fix_before,
                       node.fix_example_after as fix_after,
                       node.confidence as confidence,
                       score
                ORDER BY score DESC, node.confidence DESC
                LIMIT $lim
            """, search_text=search_text, err_type=error_type, lim=limit)
            
            return [dict(record) for record in result]
    
    def get_manual_gold_standard(self, error_type: str) -> Optional[Dict]:
        """Get manual gold-standard pattern (highest quality)"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (e:ErrorPattern)-[:FROM_SOURCE]->(s:Source {name: 'manual'})
                WHERE e.error_type = $err_type
                RETURN e.error_id as error_id,
                       e.error_message as error_message,
                       e.fix_description as fix_description,
                       e.fix_example_before as fix_before,
                       e.fix_example_after as fix_after,
                       e.confidence as confidence
                ORDER BY e.confidence DESC
                LIMIT 1
            """, err_type=error_type)
            
            record = result.single()
            return dict(record) if record else None
    
    def get_tool_specific_fixes(self, error_type: str, tool: str, limit: int = 3) -> List[Dict]:
        """Get fixes specific to a tool (iverilog, verilator, yosys)"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (e:ErrorPattern)-[:FROM_TOOL]->(t:Tool {name: $tool_name})
                WHERE e.error_type = $err_type
                    AND e.confidence >= 0.8
                    AND e.fix_description IS NOT NULL
                RETURN e.error_message as error_message,
                       e.fix_description as fix_description,
                       e.fix_example_before as fix_before,
                       e.fix_example_after as fix_after,
                       e.confidence as confidence
                ORDER BY e.confidence DESC
                LIMIT $lim
            """, err_type=error_type, tool_name=tool, lim=limit)
            
            return [dict(record) for record in result]
    
    def get_high_quality_similar(self, error_type: str, limit: int = 5) -> List[Dict]:
        """Get high-quality similar errors via graph relationships"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (e:ErrorPattern {error_type: $err_type})-[:HIGH_QUALITY_SIMILAR]-(similar)
                WHERE similar.fix_description IS NOT NULL
                RETURN DISTINCT similar.error_message as error_message,
                       similar.fix_description as fix_description,
                       similar.fix_example_before as fix_before,
                       similar.fix_example_after as fix_after,
                       similar.confidence as confidence
                ORDER BY similar.confidence DESC
                LIMIT $lim
            """, err_type=error_type, lim=limit)
            
            return [dict(record) for record in result]
    
    def get_comprehensive_fix_context(self, error_message: str, error_type: str, tool: str = 'iverilog') -> Dict:
        """
        **THE BIG ONE** - Get ALL KG knowledge for fixing an error
        """
        context = {
            'error_type': error_type,
            'tool': tool,
            'similar_errors': [],
            'manual_gold_standard': None,
            'tool_specific_fixes': [],
            'high_quality_similar': []
        }
        
        # 1. Similar errors by message (with sanitization)
        try:
            context['similar_errors'] = self.find_similar_errors(error_message, error_type, limit=5)
        except Exception as e:
            import logging
            logging.getLogger('neo4j_client').debug(f"KG search failed: {e}")
            context['similar_errors'] = []
        
        # 2. Manual gold standard
        context['manual_gold_standard'] = self.get_manual_gold_standard(error_type)
        
        # 3. Tool-specific fixes
        context['tool_specific_fixes'] = self.get_tool_specific_fixes(error_type, tool, limit=3)
        
        # 4. High-quality similar via graph relationships
        context['high_quality_similar'] = self.get_high_quality_similar(error_type, limit=5)
        
        return context
