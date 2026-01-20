from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

load_dotenv()

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME") 
PASSWORD = os.getenv("NEO4J_PASSWORD")

print(f"Testing connection to: {URI}")

try:
    # Try with verify_connectivity=False to bypass routing check
    driver = GraphDatabase.driver(
        URI, 
        auth=(USERNAME, PASSWORD),
        max_connection_lifetime=3600
    )
    
    # Verify connection works
    driver.verify_connectivity()
    
    print("✅ Connection verified!")
    
    with driver.session() as session:
        result = session.run("RETURN 'Hello from Pranav!' as message")
        message = result.single()["message"]
        print(f"✅ {message}")
        print("✅ Neo4j connection successful!")
    
    driver.close()
    print("\n🎉 All tests passed! Neo4j is ready!")
    
except Exception as e:
    print(f"❌ Connection failed: {e}")
    print("\nTroubleshooting:")
    print("1. Check if instance is fully running in console")
    print("2. Try waiting another 30-60 seconds")
    print("3. Check firewall/VPN settings")
