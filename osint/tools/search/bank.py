"""Offline curated coding-problem bank (no network, no keys).

The default fallback when web search is unavailable. Matching is a simple keyword
overlap against the query so it is deterministic and dependency-free.
"""
from __future__ import annotations

from typing import Final

_PROBLEMS: Final = (
    {
        "keywords": ("array", "two sum", "hash", "sum"),
        "difficulty": "easy",
        "title": "Two Sum",
        "statement": "Given an array of integers and a target, return the indices of the "
        "two numbers that add up to the target. Can you do it in one pass?",
    },
    {
        "keywords": ("string", "anagram", "hash", "frequency"),
        "difficulty": "easy",
        "title": "Valid Anagram",
        "statement": "Given two strings, decide whether one is an anagram of the other. "
        "Talk through time and space trade-offs.",
    },
    {
        "keywords": ("linked list", "reverse", "pointer"),
        "difficulty": "easy",
        "title": "Reverse a Linked List",
        "statement": "Reverse a singly linked list in place and explain the pointer "
        "manipulation. Then do it recursively.",
    },
    {
        "keywords": ("tree", "binary", "traversal", "bfs", "level"),
        "difficulty": "medium",
        "title": "Binary Tree Level-Order Traversal",
        "statement": "Return the node values of a binary tree level by level. Which data "
        "structure drives the traversal, and what is the complexity?",
    },
    {
        "keywords": ("graph", "bfs", "dfs", "shortest", "grid"),
        "difficulty": "medium",
        "title": "Number of Islands",
        "statement": "Given a grid of land and water, count the number of islands. Walk me "
        "through your traversal and how you avoid revisiting cells.",
    },
    {
        "keywords": ("dynamic", "dp", "subsequence", "knapsack"),
        "difficulty": "medium",
        "title": "Longest Increasing Subsequence",
        "statement": "Find the length of the longest strictly increasing subsequence. Start "
        "with the O(n^2) DP, then push toward O(n log n).",
    },
    {
        "keywords": ("interval", "merge", "sort", "scheduling"),
        "difficulty": "medium",
        "title": "Merge Intervals",
        "statement": "Given a list of intervals, merge all overlapping ones. What's the role "
        "of sorting and the resulting complexity?",
    },
    {
        "keywords": ("design", "lru", "cache", "system"),
        "difficulty": "medium",
        "title": "LRU Cache",
        "statement": "Design an LRU cache with O(1) get and put. Which two data structures "
        "do you combine, and why?",
    },
    {
        "keywords": ("concurrency", "lock", "thread", "rate", "limiter"),
        "difficulty": "hard",
        "title": "Token-Bucket Rate Limiter",
        "statement": "Design a thread-safe token-bucket rate limiter. How do you refill "
        "tokens and avoid contention under high concurrency?",
    },
    {
        "keywords": ("heap", "priority", "kth", "top", "stream"),
        "difficulty": "hard",
        "title": "Top K Frequent Elements",
        "statement": "Return the k most frequent elements in an array, ideally better than "
        "sorting everything. What does a heap buy you here?",
    },
)


def _score(problem: dict, terms: set[str]) -> int:
    return sum(1 for keyword in problem["keywords"] if any(keyword in t or t in keyword for t in terms))


class BankBackend:
    """Selects the best-matching curated problem for a query."""

    name = "bank"

    async def search_problem(self, query: str, difficulty: str = "") -> str:
        terms = {t for t in query.lower().split() if t}
        ranked = sorted(_PROBLEMS, key=lambda p: _score(p, terms), reverse=True)
        # Prefer a difficulty match among the top candidates when one is requested.
        best = ranked[0]
        if difficulty:
            for problem in ranked[:3]:
                if problem["difficulty"] == difficulty.lower():
                    best = problem
                    break
        return f"{best['title']} ({best['difficulty']}): {best['statement']}"
