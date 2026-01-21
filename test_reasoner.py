from agents.designer_agent import DesignerAgent
from agents.verifier_agent import VerifierAgent
from agents.reasoner_agent import ReasonerAgent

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

print("🧠 Testing Reasoner Agent (The Brain!)")
print("=" * 70)

# Step 1: Design analysis
designer = DesignerAgent()
design = designer.analyze(code)
print(f"Design: {designer.get_summary(design)}")

# Step 2: Verification
print("\n🔧 Verification...")
verifier = VerifierAgent()
verification = verifier.verify_all(code, design)
print(f"{verifier.get_summary(verification)}")

# Step 3: REASONING (queries KG!)
print("\n🧠 Reasoning with Knowledge Graph...")
reasoner = ReasonerAgent()
reasoning = reasoner.analyze_failures(code, design, verification, [])

print(f"\n✅ Analysis complete!")
print(f"Issues analyzed: {reasoning['issue_count']}")
print(f"Strategy: {reasoning['overall_strategy']}")

print("\n" + "=" * 70)
print("KG-POWERED CONTEXT FOR HEALER AGENT:")
print("=" * 70)
print(reasoner.format_for_prompt(reasoning))

reasoner.close()
