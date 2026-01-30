"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: METRICS COLLECTOR
 Track performance metrics across the pipeline
═══════════════════════════════════════════════════════════════════════════════

This module tracks all metrics for observability and debugging:
- Agent performance (time, tokens, success rate)
- Stage performance
- Overall system metrics

Author: RTL-Autopilot
Date: January 29, 2026
"""

import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class AgentMetric:
    """Metrics for a single agent call"""
    agent_name: str
    start_time: float
    end_time: float
    duration: float
    success: bool
    tokens_used: int = 0
    error: Optional[str] = None


@dataclass
class StageMetric:
    """Metrics for a complete stage"""
    stage_name: str
    start_time: float
    end_time: float
    duration: float
    success: bool
    iterations: int = 1
    agent_calls: List[AgentMetric] = field(default_factory=list)


class MetricsCollector:
    """
    Collects and tracks all metrics throughout pipeline execution
    
    Usage:
        metrics = MetricsCollector()
        
        with metrics.track_agent('healer'):
            result = healer.generate_fix(...)
            metrics.record_tokens(result['tokens_used'])
        
        summary = metrics.get_summary()
    """
    
    def __init__(self):
        self.agent_metrics: List[AgentMetric] = []
        self.stage_metrics: List[StageMetric] = []
        
        # Current tracking context
        self._current_agent: Optional[str] = None
        self._current_agent_start: Optional[float] = None
        self._current_stage: Optional[str] = None
        self._current_stage_start: Optional[float] = None
        self._current_stage_agents: List[AgentMetric] = []
    
    # ═══════════════════════════════════════════════════════════════════════
    # AGENT TRACKING
    # ═══════════════════════════════════════════════════════════════════════
    
    def start_agent(self, agent_name: str):
        """Start tracking an agent call"""
        self._current_agent = agent_name
        self._current_agent_start = time.time()
    
    def end_agent(self, success: bool, tokens_used: int = 0, error: Optional[str] = None):
        """End tracking an agent call"""
        if not self._current_agent or not self._current_agent_start:
            return
        
        end_time = time.time()
        duration = end_time - self._current_agent_start
        
        metric = AgentMetric(
            agent_name=self._current_agent,
            start_time=self._current_agent_start,
            end_time=end_time,
            duration=duration,
            success=success,
            tokens_used=tokens_used,
            error=error
        )
        
        self.agent_metrics.append(metric)
        self._current_stage_agents.append(metric)
        
        self._current_agent = None
        self._current_agent_start = None
    
    def track_agent(self, agent_name: str):
        """Context manager for agent tracking"""
        class AgentTracker:
            def __init__(self, collector, name):
                self.collector = collector
                self.name = name
                self.tokens = 0
                self.error = None
            
            def __enter__(self):
                self.collector.start_agent(self.name)
                return self
            
            def __exit__(self, exc_type, exc_val, exc_tb):
                success = exc_type is None
                error = str(exc_val) if exc_val else None
                self.collector.end_agent(success, self.tokens, error)
                return False  # Don't suppress exceptions
            
            def record_tokens(self, tokens: int):
                self.tokens = tokens
        
        return AgentTracker(self, agent_name)
    
    # ═══════════════════════════════════════════════════════════════════════
    # STAGE TRACKING
    # ═══════════════════════════════════════════════════════════════════════
    
    def start_stage(self, stage_name: str):
        """Start tracking a stage"""
        self._current_stage = stage_name
        self._current_stage_start = time.time()
        self._current_stage_agents = []
    
    def end_stage(self, success: bool, iterations: int = 1):
        """End tracking a stage"""
        if not self._current_stage or not self._current_stage_start:
            return
        
        end_time = time.time()
        duration = end_time - self._current_stage_start
        
        metric = StageMetric(
            stage_name=self._current_stage,
            start_time=self._current_stage_start,
            end_time=end_time,
            duration=duration,
            success=success,
            iterations=iterations,
            agent_calls=self._current_stage_agents.copy()
        )
        
        self.stage_metrics.append(metric)
        
        self._current_stage = None
        self._current_stage_start = None
        self._current_stage_agents = []
    
    # ═══════════════════════════════════════════════════════════════════════
    # SUMMARY & ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════
    
    def get_summary(self) -> Dict:
        """Get complete metrics summary"""
        
        # Agent stats
        agent_stats = defaultdict(lambda: {
            'calls': 0,
            'successes': 0,
            'failures': 0,
            'total_time': 0.0,
            'total_tokens': 0,
            'avg_time': 0.0,
            'success_rate': 0.0
        })
        
        for metric in self.agent_metrics:
            stats = agent_stats[metric.agent_name]
            stats['calls'] += 1
            stats['total_time'] += metric.duration
            stats['total_tokens'] += metric.tokens_used
            
            if metric.success:
                stats['successes'] += 1
            else:
                stats['failures'] += 1
        
        # Calculate averages
        for agent_name, stats in agent_stats.items():
            if stats['calls'] > 0:
                stats['avg_time'] = stats['total_time'] / stats['calls']
                stats['success_rate'] = stats['successes'] / stats['calls']
        
        # Stage stats
        stage_stats = {}
        for metric in self.stage_metrics:
            stage_stats[metric.stage_name] = {
                'duration': metric.duration,
                'success': metric.success,
                'iterations': metric.iterations,
                'agent_calls': len(metric.agent_calls)
            }
        
        # Overall stats
        total_time = sum(m.duration for m in self.stage_metrics)
        total_tokens = sum(m.tokens_used for m in self.agent_metrics)
        total_agent_calls = len(self.agent_metrics)
        successful_agents = sum(1 for m in self.agent_metrics if m.success)
        
        return {
            'overall': {
                'total_time': total_time,
                'total_tokens': total_tokens,
                'total_agent_calls': total_agent_calls,
                'successful_calls': successful_agents,
                'agent_success_rate': successful_agents / total_agent_calls if total_agent_calls > 0 else 0
            },
            'agents': dict(agent_stats),
            'stages': stage_stats
        }
    
    def print_summary(self):
        """Print human-readable metrics summary"""
        summary = self.get_summary()
        
        print("\n" + "═"*70)
        print("📊 METRICS SUMMARY")
        print("═"*70)
        
        # Overall
        overall = summary['overall']
        print(f"\n⏱️  Total Time: {overall['total_time']:.2f}s")
        print(f"🎯 Total Agent Calls: {overall['total_agent_calls']}")
        print(f"✅ Success Rate: {overall['agent_success_rate']*100:.1f}%")
        print(f"💬 Total Tokens: {overall['total_tokens']:,}")
        
        # Per-agent breakdown
        if summary['agents']:
            print(f"\n📊 Agent Performance:")
            for agent_name, stats in sorted(summary['agents'].items()):
                print(f"\n   {agent_name}:")
                print(f"      Calls: {stats['calls']}")
                print(f"      Success Rate: {stats['success_rate']*100:.1f}%")
                print(f"      Avg Time: {stats['avg_time']:.2f}s")
                if stats['total_tokens'] > 0:
                    print(f"      Total Tokens: {stats['total_tokens']:,}")
        
        # Per-stage breakdown
        if summary['stages']:
            print(f"\n📊 Stage Performance:")
            for stage_name, stats in summary['stages'].items():
                status = "✅" if stats['success'] else "❌"
                print(f"\n   {status} {stage_name}:")
                print(f"      Duration: {stats['duration']:.2f}s")
                print(f"      Iterations: {stats['iterations']}")
                print(f"      Agent Calls: {stats['agent_calls']}")
        
        print("═"*70 + "\n")
