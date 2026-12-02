import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, os.environ.get('MEDIASSIST_BACKEND', str(Path(__file__).resolve().parents[2] / 'capstone' / 'backend')))
from chat_features import citations_for, numbered_context, rewrite_followup, suggested_questions

class ChatFeaturesTests(unittest.TestCase):
    def test_search_links_never_claim_exact_provenance(self):
        source = citations_for(['CONDITION: <b>Diabetes</b>\nSUMMARY: Some text'], 'condition')[0]
        self.assertEqual(source['title'], 'Diabetes')
        self.assertEqual(source['link_kind'], 'search')
        self.assertEqual(source['url'], 'https://medlineplus.gov/search/?query=Diabetes')
    def test_untrusted_links_are_not_used(self):
        source = citations_for(['DRUG: Test\nhttps://evil.example/secret'], 'drug')[0]
        self.assertEqual(source['link_kind'], 'search')
        self.assertNotIn('evil.example', source['url'])
    def test_exact_source_only_when_present(self):
        source = citations_for(['Paper\nhttps://pubmed.ncbi.nlm.nih.gov/123/'], 'pubmed')[0]
        self.assertEqual(source['link_kind'], 'source')
    def test_dataset_excerpt_has_no_fabricated_url(self):
        source = citations_for(['Patient: example'], 'semantic')[0]
        self.assertIsNone(source['url'])
    def test_numbers_match_prompt(self):
        excerpts = ['First', 'Second']
        self.assertEqual(numbered_context(excerpts), '[1] First\n\n[2] Second')
        self.assertEqual([c['id'] for c in citations_for(excerpts, 'condition')], ['1', '2'])
    def test_context_request_includes_short_followup(self):
        seen = {}
        def create(**kwargs):
            seen.update(kwargs)
            return NS(choices=[NS(message=NS(content=json.dumps({'question': 'What are the side effects of ibuprofen?', 'clarification': None})))])
        client = NS(chat=NS(completions=NS(create=create)))
        answer = rewrite_followup(client, 'And side effects?', [NS(role='user', content='What is ibuprofen?')])
        self.assertIn('ibuprofen', answer['question'])
        self.assertEqual(json.loads(seen['messages'][-1]['content'])['question'], 'And side effects?')
    def test_bad_rewrite_is_rejected(self):
        client = NS(chat=NS(completions=NS(create=lambda **kw: NS(choices=[NS(message=NS(content='{"question": [], "clarification": null}'))]))))
        with self.assertRaises(ValueError): rewrite_followup(client, 'it?', [NS(role='user', content='hello')])
    def test_next_questions_are_bounded(self):
        self.assertLessEqual(len(suggested_questions('drug', 'test')), 3)

if __name__ == '__main__': unittest.main()
