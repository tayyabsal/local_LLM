"""
PERFECT RETRIEVAL PIPELINE - PRODUCTION VERSION
================================================
Optimized for 74-FAQ dataset with realistic thresholds
"""

import re
import json
from typing import Dict, List, Tuple
from collections import Counter

# ─────────────────────────────────────────────────────────────────────────────
# PERFECT KEYWORD MATCHING ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class PerfectKeywordMatcher:
    """Advanced keyword matching with synonyms and intelligent scoring"""
    
    SYNONYMS = {
        'apply': ['application', 'applying', 'apply for', 'eligibility', 'eligible'],
        'admission': ['admit', 'admissions', 'enroll', 'intake', 'join', 'entry'],
        'net': ['national entry test', 'net exam', 'entry test', 'examination'],
        'mbbs': ['medical', 'medicine', 'nshs', 'medical school', 'md'],
        'ug': ['undergraduate', 'engineering', 'computing', 'bs', 'bachelor'],
        'bshnd': ['nutrition', 'diet', 'health', 'nutrition science'],
        'fee': ['fees', 'cost', 'payment', 'charges', 'tuition', 'expense'],
        'merit': ['merit-based', 'merit list', 'ranking', 'rank', 'competitive'],
        'hostel': ['accommodation', 'dorm', 'residence', 'housing'],
        'scholarship': ['grant', 'financial aid', 'assistance', 'support'],
        'international': ['foreign', 'overseas', 'foreign student', 'international student'],
        'mdcat': ['medical college admission test', 'medical test'],
        'ics': ['computer science', 'computing background', 'computer studies'],
        'fsc': ['intermediate', 'pre-medical', 'pre-engineering', 'pre med'],
        'test': ['exam', 'examination', 'assessment', 'screening'],
        'result': ['outcome', 'mark', 'score', 'grade'],
        'category': ['program', 'programme', 'major', 'field'],
    }
    
    STOP_WORDS = {
        "what", "is", "are", "how", "the", "a", "an", "in", "of", "to",
        "for", "do", "does", "can", "i", "me", "my", "about", "at", "nust",
        "tell", "please", "give", "want", "know", "could", "would", "should",
        "if", "will", "be", "have", "has", "or", "and", "with", "from",
        "by", "as", "on", "this", "that", "it", "its", "we", "you", "they",
        "hello", "hi", "thanks", "thank", "ok", "okay", "yeah", "yes", "no",
    }
    
    def __init__(self):
        self.synonyms = self.SYNONYMS
        self.stop_words = self.STOP_WORDS
    
    def normalize_text(self, text: str) -> str:
        """Normalize text for matching"""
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
            if token in self.synonyms:
                expanded.update(self.synonyms[token])
            for key, syns in self.synonyms.items():
                if token in syns:
                    expanded.add(key)
        
        return expanded
    
    def score_match(self, faq_question: str, faq_answer: str, query_tokens: set) -> Tuple[float, list]:
        """Score FAQ match. Returns (confidence, matched_terms)"""
        q_text = self.normalize_text(faq_question)
        a_text = self.normalize_text(faq_answer)
        
        matched_terms = []
        
        # Check each query token
        q_words = q_text.split()
        for token in query_tokens:
            # Exact match in question (highest priority)
            if token in q_words:
                matched_terms.append(token)
            # Substring match in question
            elif any(token in word for word in q_words):
                matched_terms.append(token)
            # Substring match in answer
            elif token in a_text:
                matched_terms.append(token)
        
        if not matched_terms:
            return 0.0, []
        
        # Scoring formula:
        # - Base: what fraction of query tokens matched (0-1)
        # - Boost: for good matches (more tokens = higher boost)
        match_ratio = len(set(matched_terms)) / len(query_tokens)
        boost = min(1.0, len(set(matched_terms)) / 5.0)  # Boost for 5+ matches
        
        score = match_ratio * (0.6 + boost * 0.4)
        
        return min(1.0, score), list(set(matched_terms))


# ─────────────────────────────────────────────────────────────────────────────
# PRODUCTION PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

class PerfectRetrievalPipeline:
    """
    Main retrieval pipeline with realistic thresholds for small FAQ dataset
    """
    
    DIRECT_ANSWER_THRESHOLD = 0.20    # Return FAQ directly if >= 20% confidence
    MULTIPLE_MATCHES_THRESHOLD = 0.15  # Show multiple options if >= 15%
    MIN_RESULT_THRESHOLD = 0.08       # Minimum to return anything
    
    def __init__(self, faqs: list):
        self.faqs = faqs
        self.matcher = PerfectKeywordMatcher()
        self._ensure_faq_ids()
    
    def _ensure_faq_ids(self):
        for i, faq in enumerate(self.faqs):
            faq['id'] = i
    
    def retrieve(self, query: str, top_k: int = 3) -> Dict:
        """
        Perfect retrieval - returns FAQ(s) based on confidence
        """
        if not query or not query.strip():
            return {'status': 'error', 'message': 'Empty query'}
        
        expanded_query = self.matcher.expand_query(query)
        
        if not expanded_query:
            return {'status': 'no_tokens', 'message': 'Query has no meaningful tokens'}
        
        # Score all FAQs
        all_scores = []
        for i, faq in enumerate(self.faqs):
            score, terms = self.matcher.score_match(
                faq.get('question', ''),
                faq.get('answer', ''),
                expanded_query
            )
            if score > 0:
                all_scores.append((i, score, terms, faq))
        
        # Sort by score
        all_scores.sort(key=lambda x: -x[1])
        
        # NO MATCHES
        if not all_scores or all_scores[0][1] < self.MIN_RESULT_THRESHOLD:
            return {
                'status': 'no_match',
                'message': 'Could not find relevant FAQs',
                'confidence': 0.0,
            }
        
        best_score = all_scores[0][1]
        
        # HIGH CONFIDENCE - Return single FAQ directly (NO LLM!)
        if best_score >= self.DIRECT_ANSWER_THRESHOLD:
            idx, score, terms, faq = all_scores[0]
            return {
                'status': 'success',
                'method': 'keyword_direct',
                'confidence': score,
                'answer': faq['answer'],
                'question': faq['question'],
                'category': faq.get('category'),
                'exact_match': True,
                'matched_terms': terms,
                'url': faq.get('url'),
                'sources': [idx],
            }
        
        # MEDIUM CONFIDENCE - Show top matches
        if best_score >= self.MULTIPLE_MATCHES_THRESHOLD:
            top_matches = all_scores[:top_k]
            
            return {
                'status': 'success',
                'method': 'keyword_multi',
                'confidence': best_score,
                'answer': top_matches[0][3]['answer'],
                'question': top_matches[0][3]['question'],
                'category': top_matches[0][3].get('category'),
                'exact_match': True,
                'matched_terms': top_matches[0][2],
                'alternatives': [
                    {
                        'question': m[3]['question'],
                        'category': m[3].get('category'),
                        'confidence': m[1],
                    }
                    for m in top_matches[1:]
                ],
                'sources': [m[0] for m in top_matches],
            }
        
        # LOW CONFIDENCE - Might need LLM or clarification
        if best_score >= self.MIN_RESULT_THRESHOLD:
            idx, score, terms, faq = all_scores[0]
            return {
                'status': 'low_confidence',
                'confidence': score,
                'best_guess': faq['answer'][:100] + '...',
                'question': faq['question'],
                'message': 'Low confidence - might need clarification',
                'matched_terms': terms,
            }
        
        return {'status': 'failure', 'message': 'No matches found'}


# ─────────────────────────────────────────────────────────────────────────────
# TEST & DEMO
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with open('nust_faqs.json') as f:
        faqs = json.load(f)
    
    pipeline = PerfectRetrievalPipeline(faqs)
    
    test_queries = [
        "How to apply for UG admission?",
        "What are NET fees?",
        "Can international students apply for MBBS?",
        "Tell me about hostel facilities",
        "What is MDCAT?",
        "Random xyz query that makes no sense",
    ]
    
    print("\n" + "="*80)
    print("PERFECT RETRIEVAL PIPELINE - PRODUCTION VERSION")
    print("="*80 + "\n")
    
    for query in test_queries:
        result = pipeline.retrieve(query)
        print(f"Q: {query}")
        print(f"Status: {result.get('status')}")
        print(f"Confidence: {result.get('confidence', 'N/A'):.1%}")
        print(f"Method: {result.get('method', 'N/A')}")
        
        if result.get('answer'):
            print(f"A: {result['answer'][:150]}...")
        
        if result.get('alternatives'):
            print(f"Alternatives: {len(result['alternatives'])} other options available")
        
        print("-" * 80 + "\n")
