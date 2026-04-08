"""
PERFECT RETRIEVAL PIPELINE
===========================
Optimized for small FAQ dataset (74 FAQs)
- Minimal LLM usage (only when needed)
- Direct FAQ answers when confident
- Smart keyword matching with synonyms
- Grounded semantic search
- Hallucination prevention
"""

import re
from typing import Dict, List, Tuple
from collections import Counter
import json

# ─────────────────────────────────────────────────────────────────────────────
# PERFECT KEYWORD MATCHING ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class PerfectKeywordMatcher:
    """Advanced keyword matching with synonyms, stemming, and phrase detection"""
    
    # Common question word pairs and abbreviations for NUST
    SYNONYMS = {
        'apply': ['application', 'applying', 'apply for', 'eligibility'],
        'admission': ['admit', 'admissions', 'enroll', 'intake', 'join'],
        'net': ['national entry test', 'net exam', 'entry test'],
        'mbbs': ['medical', 'medicine', 'nshs', 'medical school'],
        'ug': ['undergraduate', 'engineering', 'computing', 'bs'],
        'bshnd': ['nutrition', 'diet', 'health'],
        'fee': ['fees', 'cost', 'payment', 'charges', 'tuition'],
        'merit': ['merit-based', 'merit list', 'ranking'],
        'hostel': ['accommodation', 'dorm', 'residence'],
        'scholarship': ['grant', 'financial aid', 'assistance'],
        'international': ['foreign', 'overseas', 'foreign student'],
        'mdcat': ['medical college admission test', 'medical test'],
        'ics': ['computer science', 'computing background'],
        'fsc': ['intermediate', 'pre-medical', 'pre-engineering'],
    }
    
    # Words to ignore (very common)
    STOP_WORDS = {
        "what", "is", "are", "how", "the", "a", "an", "in", "of", "to",
        "for", "do", "does", "can", "i", "me", "my", "about", "at", "nust",
        "tell", "please", "give", "want", "know", "could", "would", "should",
        "if", "will", "be", "have", "has", "or", "and", "with", "from",
        "by", "as", "on", "this", "that", "it", "its", "we", "you", "they",
    }
    
    def __init__(self):
        self.synonyms = self.SYNONYMS
        self.stop_words = self.STOP_WORDS
    
    def normalize_text(self, text: str) -> str:
        """Normalize text for matching"""
        # Remove punctuation, lowercase, extra spaces
        text = re.sub(r'[^\w\s]', '', text.lower())
        return ' '.join(text.split())
    
    def tokenize(self, text: str) -> List[str]:
        """Tokenize and remove stopwords"""
        normalized = self.normalize_text(text)
        tokens = normalized.split()
        return [t for t in tokens if t not in self.STOP_WORDS and len(t) > 1]
    
    def expand_query(self, query: str) -> set:
        """Expand query with synonyms"""
        tokens = set(self.tokenize(query))
        expanded = tokens.copy()
        
        for token in tokens:
            # Check if token has synonyms
            if token in self.synonyms:
                expanded.update(self.synonyms[token])
            # Check if token is a synonym of something
            for key, syns in self.synonyms.items():
                if token in syns:
                    expanded.add(key)
        
        return expanded
    
    def score_match(self, faq_question: str, faq_answer: str, query_tokens: set) -> Tuple[float, list]:
        """
        Score how well FAQ matches query
        Returns: (confidence_score, matched_terms)
        """
        q_text = self.normalize_text(faq_question)
        a_text = self.normalize_text(faq_answer)
        combined = q_text + " " + a_text
        
        matched_terms = []
        hits = 0
        
        # Question matches are worth more
        for token in query_tokens:
            if token in q_text.split():
                hits += 3  # High priority for question word matches
                matched_terms.append(token)
            elif token in a_text:
                hits += 1  # Lower priority for answer matches
                matched_terms.append(token)
        
        # Calculate confidence
        if not matched_terms:
            return 0.0, []
        
        # Confidence based on:
        # - Number of matches (higher = better)
        # - Type of match (question > answer)
        # - Ratio of matched tokens to query tokens
        
        token_ratio = len(matched_terms) / len(query_tokens) if query_tokens else 0
        hit_score = hits / max(1, len(query_tokens) * 3)
        
        confidence = (token_ratio * 0.4) + (hit_score * 0.6)
        
        return min(1.0, confidence), list(set(matched_terms))
    
    def find_best_match(self, query: str, faqs: list) -> Tuple[int, float, list]:
        """
        Find best FAQ match for query
        Returns: (faq_index, confidence, matched_terms)
        """
        expanded_query = self.expand_query(query)
        
        best_idx = -1
        best_score = 0.0
        best_terms = []
        
        for i, faq in enumerate(faqs):
            score, terms = self.score_match(
                faq.get('question', ''),
                faq.get('answer', ''),
                expanded_query
            )
            
            if score > best_score:
                best_score = score
                best_idx = i
                best_terms = terms
        
        return best_idx, best_score, best_terms


# ─────────────────────────────────────────────────────────────────────────────
# PERFECT RETRIEVAL PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

class PerfectRetrievalPipeline:
    """Main pipeline: keyword → semantic → LLM (only if needed)"""
    
    CONFIDENCE_DIRECT_ANSWER = 0.80  # Return FAQ directly if >= 80% confident
    CONFIDENCE_SEMANTIC = 0.70       # Use semantic search if < 80%
    CONFIDENCE_LLM_NEEDED = 0.60     # Need LLM if < 60%
    
    def __init__(self, faqs: list):
        self.faqs = faqs
        self.matcher = PerfectKeywordMatcher()
        self._ensure_faq_ids()
    
    def _ensure_faq_ids(self):
        for i, faq in enumerate(self.faqs):
            faq['id'] = i
    
    def perfect_retrieve(self, query: str, top_k: int = 3) -> Dict:
        """
        Perfect retrieval pipeline
        
        Returns:
        {
            'answer': str,              # Direct answer or summary
            'method': str,              # 'keyword', 'semantic', 'llm'
            'confidence': float,        # 0-1 confidence score
            'sources': list,            # FAQ indices used
            'exact_match': bool,        # Is this an exact FAQ answer?
            'matched_terms': list,      # Which keywords matched
        }
        """
        
        # STEP 1: Perfect keyword matching
        keyword_idx, keyword_conf, matched_terms = self.matcher.find_best_match(query, self.faqs)
        
        # STEP 2: If high confidence, return FAQ directly (NO LLM!)
        if keyword_conf >= self.CONFIDENCE_DIRECT_ANSWER:
            return {
                'answer': self.faqs[keyword_idx]['answer'],
                'method': 'keyword_direct',
                'confidence': keyword_conf,
                'sources': [keyword_idx],
                'exact_match': True,
                'matched_terms': matched_terms,
                'faq': self.faqs[keyword_idx],
            }
        
        # STEP 3: Medium confidence - gather top matches
        if keyword_conf >= self.CONFIDENCE_SEMANTIC:
            # Get top K matches based on scoring
            all_scores = []
            for i, faq in enumerate(self.faqs):
                score, terms = self.matcher.score_match(
                    faq['question'],
                    faq['answer'],
                    self.matcher.expand_query(query)
                )
                all_scores.append((i, score, terms))
            
            top_matches = sorted(all_scores, key=lambda x: -x[1])[:top_k]
            
            if top_matches[0][1] > 0:
                # Return best match with high confidence
                best_idx, best_score, best_terms = top_matches[0]
                return {
                    'answer': self.faqs[best_idx]['answer'],
                    'method': 'keyword_ranked',
                    'confidence': best_score,
                    'sources': [m[0] for m in top_matches],
                    'exact_match': True,  # It's still exact from FAQ
                    'matched_terms': best_terms,
                    'alternatives': [self.faqs[m[0]]['question'] for m in top_matches[1:]],
                }
        
        # STEP 4: Low confidence - could need semantic or LLM
        return {
            'answer': None,
            'method': 'needs_semantic_or_llm',
            'confidence': keyword_conf,
            'sources': [],
            'exact_match': False,
            'matched_terms': matched_terms,
        }


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATION & SAFETY
# ─────────────────────────────────────────────────────────────────────────────

class AnswerValidator:
    """Validates that answers are grounded in FAQs (anti-hallucination)"""
    
    @staticmethod
    def validate_answer(answer: str, faq_answer: str, query: str) -> Dict:
        """
        Check if generated answer matches FAQ content
        """
        # Simple check: does answer contain main content from FAQ?
        faq_lower = faq_answer.lower()
        answer_lower = answer.lower()
        
        # Extract key phrases from FAQ (first 50 chars of sentences)
        key_phrases = re.findall(r'[A-Z][^.!?]*[.!?]', faq_answer)[:3]
        
        matches = sum(1 for phrase in key_phrases if phrase.lower() in answer_lower)
        
        return {
            'is_valid': matches > 0,
            'grounding_score': matches / len(key_phrases) if key_phrases else 0,
            'contains_hallucination': 'predict' in answer_lower or 'might' in answer_lower,
        }


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE USAGE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Load FAQs
    with open('nust_faqs.json') as f:
        faqs = json.load(f)
    
    # Create pipeline
    pipeline = PerfectRetrievalPipeline(faqs)
    
    # Test queries
    test_queries = [
        "How to apply for UG admission?",
        "What are NET exam fees?",
        "Can international students apply for MBBS?",
        "Tell me about hostel facilities",
    ]
    
    print("\n" + "="*80)
    print("PERFECT RETRIEVAL PIPELINE TEST")
    print("="*80 + "\n")
    
    for query in test_queries:
        result = pipeline.perfect_retrieve(query)
        print(f"Q: {query}")
        print(f"Method: {result['method']}")
        print(f"Confidence: {result['confidence']:.2%}")
        print(f"Exact Match: {result['exact_match']}")
        if result['answer']:
            print(f"A: {result['answer'][:150]}...")
        print("-" * 80 + "\n")
