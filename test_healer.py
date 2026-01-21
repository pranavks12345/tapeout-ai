from agents.designer_agent import DesignerAgent
from agents.verifier_agent import VerifierAgent
from agents.reasoner_agent import ReasonerAgent
from agents.healer_agent import HealerAgent

# Buggy code
code = """
module counter(
    input clk,
    input rst,
    output [7:0] count
);
    always @(posedge clk) begin
        if (rst)
            count = 8'b0;
        else
            count = count + 1;
    end
endmodule
"""

print("🔥 FULL AGENT PIPELINE TEST")
print("=" * 70)

# Step 1: Design
print("\n🎨 Step 1: Design Analysis...")
designer = DesignerAgent()
design = designer.analyze(code)
print(f"  {designer.get_summary(design)}")

# Step 2: Verify
print("\n🔧 Step 2: Verification...")
verifier = VerifierAgent()
verification = verifier.verify_all(code, design)
print(f"  {verifier.get_summary(verification)}")

# Step 3: Reason
print("\n🧠 Step 3: Reasoning with KG...")
reasoner = ReasonerAgent()
reasoning = reasoner.analyze_failures(code, design, verification, [])
print(f"  Strategy: {reasoning['overall_strategy']}")
print(f"  Confidence: {reasoning['insights'][0]['confidence']}")

# Step 4: HEAL
print("\n🩹 Step 4: Generating Fix...")
healer = HealerAgent()
result = healer.generate_fix(code, design, reasoning, [])

print(f"\n{'='*70}")
if result['success']:
    print("✅ FIX GENERATED SUCCESSFULLY!")
    print(f"\nChanges made:")
    for change in result['changes_made']:
        print(f"  - {change}")
    
    print(f"\nTokens used: {result.get('tokens_used', 'N/A')}")
    print(f"Confidence: {result['confidence']}")
    
    print(f"\n{'='*70}")
    print("FIXED CODE:")
    print('='*70)
    print(result['fixed_code'])
else:
    print(f"❌ FIX GENERATION FAILED: {result.get('error', 'Unknown')}")

reasoner.close()
