from neo4j import GraphDatabase
import os

# Load credentials from .env
from dotenv import load_dotenv
load_dotenv()

uri = os.getenv("NEO4J_URI")
user = os.getenv("NEO4J_USER")
password = os.getenv("NEO4J_PASSWORD")

print(f"Connecting to: {uri}")

driver = GraphDatabase.driver(uri, auth=(user, password))

try:
    # Verify connection
    driver.verify_connectivity()
    print("✅ Connected to Neo4j Aura!")
    
    # Test a simple query
    with driver.session() as session:
        result = session.run("RETURN 1 as test")
        print(f"✅ Test query worked: {result.single()['test']}")
        
    # Create a test node
    with driver.session() as session:
        session.run("CREATE (n:Test {name: 'Hello from Sriya!'})")
        print("✅ Created test node")
        
    # Query it back
    with driver.session() as session:
        result = session.run("MATCH (n:Test) RETURN n.name as name")
        for record in result:
            print(f"✅ Found node: {record['name']}")
    
    # Clean up
    with driver.session() as session:
        session.run("MATCH (n:Test) DELETE n")
        print("✅ Cleaned up test node")
    
    print("\n🎉 Neo4j Aura is working perfectly!")
    
except Exception as e:
    print(f"❌ Connection failed: {e}")
    print("\nTroubleshooting:")
    print("1. Check if database status is 'Running' in Aura console")
    print("2. Verify credentials in .env file")
    print("3. Wait a few more minutes if database just started")
    
finally:
    driver.close()
