"""
Reasoner Agent - AI-Powered KG Query & Analysis

THE DIFFERENTIATOR - Uses Claude to intelligently filter/rank KG results

Strategy:
1. Query KG for raw results (manual + similar + tool-specific)
2. Use Claude to filter irrelevant results
3. Use Claude to rank by true semantic relevance
4. Return ONLY the best, most relevant context
5. Perform deep root cause analysis with Claude

This is what makes us better than GPT-4/Copilot!

Author: Pranav
Date: January 21, 2026
"""

from typing import Dict, List, Optional
import sys
import os
from anthropic import Anthropic

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.neo4j_client import Neo4jKnowledgeGraph


class ReasonerAgent:
    """AI-powered knowledge graph reasoning"""
    
    def __init__(self):
        """Initialize with KG and Claude"""
        self.kg = Neo4jKnowledgeGraph()
        self.client = Anthropic(api_key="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")
        self.model = "claude-sonnet-4-20250514"
    
    def close(self):
        """Close connections"""
        self.kg.close()
    
    def analyze_failures(self, verilog_code: str, design_analysis: Dict, 
                        verification_results: Dict, iteration_history: List[Dict]) -> Dict:
        """
        AI-powered analysis of verification failures
        
        Uses Claude + KG for maximum intelligence
        """
        
        all_issues = verification_results.get('all_issues', [])
        
        if not all_issues:
            return {
                'has_issues': False,
                'insights': []
            }
        
        # Group related errors (using AI)
        print("      🧠 Grouping related errors...", end=" ", flush=True)
        grouped_issues = self._group_related_errors(all_issues, verilog_code)
        print(f"✓ ({len(grouped_issues)} groups)")
        
        # Analyze each group
        insights = []
        for group in grouped_issues:
            insight = self._analyze_error_group(
                group, 
                verilog_code,
                design_analysis,
                verification_results,
                iteration_history
            )
            insights.append(insight)
        
        # Build overall strategy
        overall_strategy = self._build_strategy(insights, design_analysis, iteration_history)
        
        return {
            'has_issues': True,
            'issue_count': len(all_issues),
            'grouped_count': len(grouped_issues),
            'insights': insights,
            'overall_strategy': overall_strategy,
            'complexity': design_analysis.get('complexity', 'unknown')
        }
    
    def _group_related_errors(self, issues: List[Dict], code: str) -> List[List[Dict]]:
        """
        Use Claude to group related errors
        
        Example: 3 errors about same signal 'count' → 1 group
        """
        
        if len(issues) <= 1:
            return [[issue] for issue in issues]
        
        # Build prompt for Claude
        errors_text = ""
        for i, issue in enumerate(issues, 1):
            errors_text += f"{i}. Line {issue.get('line', '?')}: {issue.get('message', 'Unknown')}\n"
        
        prompt = f"""You are analyzing Verilog compilation errors to group related issues.

ERRORS:
{errors_text}

TASK: Group errors that share the same root cause.

For example:
- "signal X not valid l-value" + "signal X declared as wire" = SAME ROOT CAUSE
- "missing semicolon line 5" + "undefined signal line 10" = DIFFERENT ROOT CAUSES

Return JSON array of groups:
[
  [1, 2],  // Error 1 and 2 are related
  [3]      // Error 3 is separate
]

Output ONLY the JSON array, nothing else."""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            temperature=0,
            messages=[{"role": "user", "content": prompt}]
        )
        
        # Parse response
        try:
            import json
            text = response.content[0].text.strip()
            # Extract JSON from response
            if '```' in text:
                text = text.split('```')[1]
                if text.startswith('json'):
                    text = text[4:]
            text = text.strip()
            
            groups_indices = json.loads(text)
            
            # Convert indices to actual error objects
            grouped = []
            for group_indices in groups_indices:
                group = [issues[i-1] for i in group_indices if 0 < i <= len(issues)]
                if group:
                    grouped.append(group)
            
            return grouped if grouped else [[issue] for issue in issues]
            
        except Exception as e:
            # Fallback: each error is its own group
            print(f" [grouping failed: {e}]", end="")
            return [[issue] for issue in issues]
    
    def _analyze_error_group(self, error_group: List[Dict], code: str, design: Dict,
                            verification: Dict, history: List[Dict]) -> Dict:
        """
        Deep analysis of an error group using KG + AI
        """
        
        # Use first error as representative
        primary_error = error_group[0]
        error_message = primary_error.get('message', '')
        error_type = primary_error.get('type', 'UNKNOWN')
        
        # Determine tool
        if not verification['results'].get('compilation', {}).get('success', True):
            tool = 'iverilog'
        else:
            tool = 'verilator'
        
        # STEP 1: Query KG for raw results
        print(f"      🧠 Querying KG for {error_type}...", end=" ", flush=True)
        kg_context = self.kg.get_comprehensive_fix_context(error_message, error_type, tool)
        
        raw_count = (
            len(kg_context.get('similar_errors', [])) +
            (1 if kg_context.get('manual_gold_standard') else 0) +
            len(kg_context.get('tool_specific_fixes', []))
        )
        print(f"✓ ({raw_count} results)")
        
        # STEP 2: Use AI to filter and rank KG results
        print(f"      🤖 AI filtering KG results...", end=" ", flush=True)
        filtered_context = self._ai_filter_kg_results(
            error_group,
            code,
            kg_context,
            error_type
        )
        
        filtered_count = (
            len(filtered_context.get('relevant_similar', [])) +
            (1 if filtered_context.get('manual_gold_standard') else 0)
        )
        print(f"✓ ({filtered_count} relevant)")
        
        # STEP 3: AI-powered root cause analysis
        print(f"      🧠 Root cause analysis...", end=" ", flush=True)
        root_cause_analysis = self._ai_root_cause_analysis(
            error_group,
            code,
            filtered_context,
            design
        )
        print("✓")
        
        # Build insight
        return {
            'error_group': error_group,
            'error_count': len(error_group),
            'primary_error': primary_error,
            'error_type': error_type,
            'tool': tool,
            'root_cause': root_cause_analysis['root_cause'],
            'why_it_happened': root_cause_analysis['why'],
            'fix_strategy': root_cause_analysis['fix_strategy'],
            'kg_context': filtered_context,
            'avoid_fixes': self._get_avoid_list(error_type, history),
            'confidence': self._assess_confidence(filtered_context, history)
        }
    
    def _ai_filter_kg_results(self, error_group: List[Dict], code: str,
                             kg_context: Dict, error_type: str) -> Dict:
        """
        Use Claude to filter KG results for TRUE relevance
        
        THIS IS THE KEY INNOVATION!
        """
        
        # Build error description
        errors_desc = "\n".join([
            f"- Line {e.get('line', '?')}: {e.get('message', 'Unknown')}"
            for e in error_group
        ])
        
        # Get all potential fixes from KG
        all_fixes = []
        
        # Manual gold standard (always keep if exists)
        manual = kg_context.get('manual_gold_standard')
        if manual:
            all_fixes.append({
                'source': 'MANUAL_GOLD_STANDARD',
                'fix_description': manual.get('fix_description', ''),
                'fix_before': manual.get('fix_before', ''),
                'fix_after': manual.get('fix_after', ''),
                'confidence': manual.get('confidence', 1.0)
            })
        
        # Similar errors
        for i, s in enumerate(kg_context.get('similar_errors', [])[:10], 1):
            all_fixes.append({
                'source': f'SIMILAR_{i}',
                'fix_description': s.get('fix_description', ''),
                'fix_before': s.get('fix_before', ''),
                'fix_after': s.get('fix_after', ''),
                'confidence': s.get('confidence', 0.5)
            })
        
        # Tool-specific
        for i, t in enumerate(kg_context.get('tool_specific_fixes', [])[:5], 1):
            all_fixes.append({
                'source': f'TOOL_SPECIFIC_{i}',
                'fix_description': t.get('fix_description', ''),
                'fix_before': t.get('fix_before', ''),
                'fix_after': t.get('fix_after', ''),
                'confidence': t.get('confidence', 0.5)
            })
        
        if len(all_fixes) <= 1:
            # Only manual or nothing - no filtering needed
            return {
                'manual_gold_standard': manual,
                'relevant_similar': []
            }
        
        # Build prompt for Claude to filter
        fixes_text = ""
        for i, fix in enumerate(all_fixes, 1):
            fixes_text += f"\n{i}. [{fix['source']}] (Confidence: {fix['confidence']:.2f})\n"
            fixes_text += f"   Fix: {fix['fix_description'][:150]}\n"
            if fix.get('fix_before'):
                fixes_text += f"   Before: {fix['fix_before'][:80]}\n"
                fixes_text += f"   After: {fix['fix_after'][:80]}\n"
        
        prompt = f"""You are a Verilog expert analyzing which fixes are RELEVANT for these errors.

ERRORS:
{errors_desc}

POTENTIAL FIXES FROM KNOWLEDGE BASE:
{fixes_text}

TASK: Rate each fix's relevance on scale 1-10.
- 10 = Directly solves this exact error
- 5 = Related but might not fully solve it
- 1 = Completely irrelevant

Return JSON:
{{
  "ratings": [
    {{"fix_num": 1, "relevance": 10, "reason": "Exactly matches the error"}},
    {{"fix_num": 2, "relevance": 3, "reason": "Different type of error"}},
    ...
  ]
}}

Focus on: Is this fix actually relevant to THIS specific error?

Output ONLY the JSON, nothing else."""

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1000,
                temperature=0,
                messages=[{"role": "user", "content": prompt}]
            )
            
            import json
            text = response.content[0].text.strip()
            if '```' in text:
                text = text.split('```')[1]
                if text.startswith('json'):
                    text = text[4:]
            text = text.strip()
            
            ratings_data = json.loads(text)
            ratings = {r['fix_num']: r['relevance'] for r in ratings_data['ratings']}
            
            # Keep fixes with relevance >= 7
            relevant_similar = []
            for i, fix in enumerate(all_fixes, 1):
                relevance = ratings.get(i, 0)
                if relevance >= 7 and fix['source'] != 'MANUAL_GOLD_STANDARD':
                    relevant_similar.append({
                        'fix_description': fix['fix_description'],
                        'fix_before': fix['fix_before'],
                        'fix_after': fix['fix_after'],
                        'confidence': fix['confidence'],
                        'relevance_score': relevance
                    })
            
            # Sort by relevance
            relevant_similar.sort(key=lambda x: x['relevance_score'], reverse=True)
            
            return {
                'manual_gold_standard': manual,
                'relevant_similar': relevant_similar[:3]  # Top 3 most relevant
            }
            
        except Exception as e:
            # Fallback: return manual + top 3 by confidence
            print(f" [AI filter failed: {e}]", end="")
            similar = kg_context.get('similar_errors', [])[:3]
            return {
                'manual_gold_standard': manual,
                'relevant_similar': [
                    {
                        'fix_description': s.get('fix_description'),
                        'fix_before': s.get('fix_before'),
                        'fix_after': s.get('fix_after'),
                        'confidence': s.get('confidence', 0.5)
                    }
                    for s in similar
                ]
            }
    
    def _ai_root_cause_analysis(self, error_group: List[Dict], code: str,
                               filtered_context: Dict, design: Dict) -> Dict:
        """
        Use Claude for deep root cause analysis
        """
        
        errors_desc = "\n".join([
            f"- Line {e.get('line', '?')}: {e.get('message', 'Unknown')}"
            for e in error_group
        ])
        
        # Build context from KG
        kg_insights = ""
        manual = filtered_context.get('manual_gold_standard')
        if manual:
            kg_insights += f"\nGOLD STANDARD FIX: {manual.get('fix_description', '')}\n"
        
        for s in filtered_context.get('relevant_similar', [])[:2]:
            kg_insights += f"SIMILAR FIX: {s.get('fix_description', '')}\n"
        
        prompt = f"""You are a Verilog expert doing ROOT CAUSE ANALYSIS.

DESIGN CONTEXT:
- Module type: {design.get('module_type', 'unknown')}
- Patterns: {', '.join(design.get('design_patterns', []))}
- Has sequential logic: {design.get('has_sequential_logic', False)}

ERRORS:
{errors_desc}

KNOWLEDGE BASE INSIGHTS:
{kg_insights}

TASK: Provide deep root cause analysis.

Return JSON:
{{
  "root_cause": "What is the ACTUAL root cause (not just symptom)?",
  "why": "WHY did this happen?",
  "fix_strategy": "Best approach to fix it"
}}

Be specific. Think deeply about the underlying issue.

Output ONLY the JSON."""

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=500,
                temperature=0,
                messages=[{"role": "user", "content": prompt}]
            )
            
            import json
            text = response.content[0].text.strip()
            if '```' in text:
                text = text.split('```')[1]
                if text.startswith('json'):
                    text = text[4:]
            text = text.strip()
            
            return json.loads(text)
            
        except Exception as e:
            # Fallback
            return {
                'root_cause': 'Error type: ' + error_group[0].get('type', 'UNKNOWN'),
                'why': 'Analysis failed',
                'fix_strategy': 'Apply standard fix for this error type'
            }
    
    def _get_avoid_list(self, error_type: str, history: List[Dict]) -> List[str]:
        """Get fixes to avoid from history"""
        avoid = []
        for iteration in history:
            if iteration.get('error_type') == error_type:
                fix_used = iteration.get('fix_strategy')
                if fix_used:
                    avoid.append(fix_used)
        return avoid
    
    def _assess_confidence(self, filtered_context: Dict, history: List[Dict]) -> str:
        """Assess confidence in fix"""
        if filtered_context.get('manual_gold_standard'):
            return 'VERY_HIGH'
        
        relevant = filtered_context.get('relevant_similar', [])
        if relevant and relevant[0].get('relevance_score', 0) >= 9:
            return 'HIGH'
        
        if len(relevant) >= 2:
            return 'MEDIUM'
        
        if len(history) > 2:
            return 'LOW'
        
        return 'MEDIUM'
    
    def _build_strategy(self, insights: List[Dict], design: Dict, history: List[Dict]) -> str:
        """Build overall strategy"""
        if not insights:
            return "No issues to fix"
        
        total_errors = sum(i['error_count'] for i in insights)
        
        if len(insights) == 1:
            return f"Fix {total_errors} related error(s): {insights[0]['root_cause']}"
        else:
            return f"Fix {total_errors} errors across {len(insights)} root causes"
    
    def format_for_prompt(self, reasoning: Dict) -> str:
        """Format for HealerAgent prompt"""
        if not reasoning.get('has_issues'):
            return "No issues found"
        
        sections = []
        sections.append(f"OVERALL STRATEGY: {reasoning['overall_strategy']}")
        sections.append("")
        
        for i, insight in enumerate(reasoning['insights'], 1):
            sections.append(f"ERROR GROUP {i}: {insight['error_type']}")
            sections.append(f"Errors in group: {insight['error_count']}")
            sections.append(f"Root Cause: {insight['root_cause']}")
            sections.append(f"Why: {insight['why_it_happened']}")
            sections.append(f"Fix Strategy: {insight['fix_strategy']}")
            sections.append(f"Confidence: {insight['confidence']}")
            
            # Manual
            manual = insight['kg_context'].get('manual_gold_standard')
            if manual:
                sections.append("")
                sections.append("  ⭐ GOLD STANDARD (Highest Quality):")
                sections.append(f"    {manual['fix_description'][:150]}")
                if manual.get('fix_before'):
                    sections.append(f"    BEFORE: {manual['fix_before'][:80]}")
                    sections.append(f"    AFTER:  {manual['fix_after'][:80]}")
            
            # Relevant similar
            relevant = insight['kg_context'].get('relevant_similar', [])
            if relevant:
                sections.append("")
                sections.append(f"  ✓ RELEVANT FIXES ({len(relevant)}):")
                for j, r in enumerate(relevant, 1):
                    sections.append(f"    {j}. {r['fix_description'][:100]}")
                    if r.get('fix_before'):
                        sections.append(f"       BEFORE: {r['fix_before'][:60]}")
                        sections.append(f"       AFTER:  {r['fix_after'][:60]}")
            
            sections.append("")
            sections.append("-" * 70)
            sections.append("")
        
        return "\n".join(sections)


# Convenience function
def analyze_with_kg(verilog_code: str, design_analysis: Dict, 
                   verification_results: Dict, iteration_history: List[Dict] = None) -> Dict:
    """Quick reasoning with AI + KG"""
    agent = ReasonerAgent()
    result = agent.analyze_failures(
        verilog_code, 
        design_analysis, 
        verification_results, 
        iteration_history or []
    )
    agent.close()
    return result