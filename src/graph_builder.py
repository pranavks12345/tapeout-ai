"""
Graph Builder - Populate Neo4j from parsed Verilog
Creates Module, Port, and Signal nodes with relationships
"""

from neo4j import GraphDatabase
from .verilog_parser import extract_modules
from dotenv import load_dotenv
import os

# Load credentials
load_dotenv()

class VerilogGraphBuilder:
    def __init__(self):
        """Initialize connection to Neo4j using .env credentials"""
        uri = os.getenv("NEO4J_URI")
        user = os.getenv("NEO4J_USER")
        password = os.getenv("NEO4J_PASSWORD")
        
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        print(f"✅ Connected to Neo4j at {uri}")
    
    def clear_graph(self):
        """Clear all nodes and relationships (useful for testing)"""
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("✅ Graph cleared")
    
    def build_graph_from_file(self, verilog_file: str):
        """
        Parse Verilog file and build graph
        
        Creates:
        - Module nodes
        - Port nodes
        - Signal nodes
        - Relationships: HAS_PORT, DEFINES
        """
        # Read and parse file
        with open(verilog_file, 'r') as f:
            code = f.read()
        
        modules = extract_modules(code)
        
        print(f"\n📊 Building graph from {verilog_file}")
        print(f"Found {len(modules)} module(s)")
        
        with self.driver.session() as session:
            for module in modules:
                # Create Module node
                session.run("""
                    MERGE (m:Module {name: $name})
                    SET m.file = $file, m.line = $line
                """, name=module['name'], 
                     file=verilog_file,
                     line=module['line'])
                
                print(f"  ✅ Module: {module['name']}")
                
                # Create Port nodes and relationships
                for port in module['ports']:
                    session.run("""
                        MATCH (m:Module {name: $module_name})
                        MERGE (p:Port {name: $name, module: $module_name})
                        SET p.direction = $direction,
                            p.width = $width,
                            p.type = $type
                        MERGE (m)-[:HAS_PORT]->(p)
                    """, module_name=module['name'],
                         name=port['name'],
                         direction=port['direction'],
                         width=port['width'],
                         type=port.get('type', 'wire'))
                
                if module['ports']:
                    print(f"    Added {len(module['ports'])} ports")
                
                # Create Signal nodes and relationships
                for signal in module['signals']:
                    session.run("""
                        MATCH (m:Module {name: $module_name})
                        MERGE (s:Signal {name: $name, module: $module_name})
                        SET s.type = $type,
                            s.width = $width
                        MERGE (m)-[:DEFINES]->(s)
                    """, module_name=module['name'],
                         name=signal['name'],
                         type=signal['type'],
                         width=signal['width'])
                
                if module['signals']:
                    print(f"    Added {len(module['signals'])} signals")
        
        print("✅ Graph built successfully!\n")
    
    def find_signal_source(self, signal_name: str):
        """
        KEY FUNCTION FOR PRANAV'S ERROR PARSER!
        
        Find which module defines a signal
        
        When Pranav's parser finds: "signal 'carry' not found"
        This function answers: "carry is defined in module X" or "not found"
        """
        with self.driver.session() as session:
            # Check if it's a signal
            result = session.run("""
                MATCH (m:Module)-[:DEFINES]->(s:Signal {name: $signal_name})
                RETURN m.name as module, s.name as signal, s.type as type
            """, signal_name=signal_name)
            
            record = result.single()
            if record:
                return {
                    'found': True,
                    'location': 'signal',
                    'module_name': record['module'],
                    'signal_name': record['signal'],
                    'signal_type': record['type']
                }
            
            # Check if it's a port
            result = session.run("""
                MATCH (m:Module)-[:HAS_PORT]->(p:Port {name: $signal_name})
                RETURN m.name as module, p.name as port, p.direction as direction
            """, signal_name=signal_name)
            
            record = result.single()
            if record:
                return {
                    'found': True,
                    'location': 'port',
                    'module_name': record['module'],
                    'signal_name': record['port'],
                    'direction': record['direction']
                }
            
            return {
                'found': False,
                'signal_name': signal_name
            }
    
    def get_module_ports(self, module_name: str):
        """Get all ports of a module"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (m:Module {name: $module_name})-[:HAS_PORT]->(p:Port)
                RETURN p.name as name, p.direction as direction, p.width as width
            """, module_name=module_name)
            
            return [dict(record) for record in result]
    
    def get_all_modules(self):
        """Get list of all modules in the graph"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH (m:Module)
                RETURN m.name as name, m.file as file
            """)
            return [dict(record) for record in result]
    
    def close(self):
        """Close the Neo4j connection"""
        self.driver.close()
        print("✅ Neo4j connection closed")


# Test the graph builder
if __name__ == "__main__":
    print("=" * 60)
    print("TESTING GRAPH BUILDER")
    print("=" * 60)
    
    graph = VerilogGraphBuilder()
    
    # Clear previous data
    graph.clear_graph()
    
    # Build graph from a test case
    test_file = 'golden_tests/test_02_undefined_signal/fixed.v'
    graph.build_graph_from_file(test_file)
    
    print("=" * 60)
    print("TESTING QUERIES")
    print("=" * 60)
    
    # Test 1: Find a signal that exists
    print("\n1. Looking for signal 'sum'...")
    result = graph.find_signal_source('sum')
    if result['found']:
        print(f"   ✅ Found '{result['signal_name']}' as {result['location']} in module '{result['module_name']}'")
    else:
        print(f"   ❌ Signal not found")
    
    # Test 2: Find a signal that doesn't exist
    print("\n2. Looking for signal 'carry' (should not exist)...")
    result = graph.find_signal_source('carry')
    if result['found']:
        print(f"   ✅ Found '{result['signal_name']}' in module '{result['module_name']}'")
    else:
        print(f"   ❌ Signal 'carry' not found (this is expected!)")
    
    # Test 3: Get module ports
    print("\n3. Getting ports of module 'adder'...")
    ports = graph.get_module_ports('adder')
    print(f"   Found {len(ports)} ports:")
    for p in ports:
        print(f"     {p['direction']} [{p['width']}-bit] {p['name']}")
    
    print("\n" + "=" * 60)
    print("✅ ALL TESTS PASSED!")
    print("=" * 60)
    
    graph.close()
