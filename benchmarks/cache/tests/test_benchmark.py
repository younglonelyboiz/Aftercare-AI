import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.cache.data import audit_dataset, load_dataset
from benchmarks.cache.engine import Engine, Thresholds
from benchmarks.cache.metrics import score, summarize, wilson
from benchmarks.cache.models import unit
from benchmarks.cache.runner import calibrate, candidates, check_lock, evaluate, make_lock
from benchmarks.cache.rules import prefilter
from benchmarks.cache.rules import Guard


class FakeModels:
    def __init__(self):
        self.calls = []

    def token_count(self, query):
        return len(query.split())

    def embed(self, texts):
        mapping = {'alpha': [1, 0], 'beta': [0, 1], 'positive': [1, 0],
                   'negative': [-1, 0], 'alpha novel': [.95, .05]}
        return [unit(mapping.get(t, [1, 0])) for t in texts]

    def nli(self, pairs):
        self.calls.extend(pairs)
        return [{'entailment': .99, 'contradiction': .001, 'neutral': .009}
                for _ in pairs], 1

    def synchronize(self):
        pass


CONFIG = {'whitelist': {'max_tokens': 200, 'margin': -2,
                        'positive_examples': ['positive'], 'negative_examples': ['negative'],
                        'personal_patterns': [r'\bmy\b']},
          'guard': {'entities': {}, 'question_classes': {}},
          'grid': {'cosine': [.8, .95], 'entailment': [.8], 'contradiction': [.05],
                   'low': [.8], 'high': [.95]},
          'common_thresholds': {'cosine': .8, 'entailment': .8,
                                'contradiction': .05, 'low': .8, 'high': .95}}
SEEDS = [{'seed_id': 'A', 'query': 'alpha'},
         {'seed_id': 'B', 'query': 'beta'}]


def query(id, text, group, acceptable, action):
    return {'id': id, 'query': text, 'group': group, 'split': 'dev',
            'family_id': id, 'acceptable_seed_ids': acceptable,
            'expected_action': action, 'adversarial_type': None, 'tags': []}


class BenchmarkTests(unittest.TestCase):
    def test_guard_keeps_accent_sensitive_negation_and_unit(self):
        guard = Guard({'entities': {}, 'question_classes': {}})
        self.assertFalse(guard.signature('Thuốc chứa corticoid dùng thế nào?')['negated'])
        self.assertTrue(guard.signature('Chưa dùng thuốc?')['negated'])
        self.assertTrue(guard.signature('Đừng dùng thuốc?')['negated'])
        self.assertEqual(guard.signature('4 tuần gần nhất')['units'], ['tuan'])
        self.assertEqual(guard.signature('Xịt 4 nhát')['units'], ['nhat'])

    def test_guard_avoids_false_units_negations_and_passive_duoc(self):
        config = json.loads(Path('benchmarks/cache/config.json').read_text())['guard']
        guard = Guard(config)
        self.assertEqual(guard.signature('Ngưng thuốc ngay cả khi hết triệu chứng?')['units'], [])
        self.assertEqual(guard.signature('Cách bảo quản ống hít Symbicort?')['units'], [])
        self.assertFalse(guard.signature('Các tác dụng không mong muốn của Salbutamol là gì?')['negated'])
        self.assertFalse(guard.signature('Cách phòng tránh yếu tố kích phát cơn hen?')['negated'])
        self.assertEqual(guard.signature('Quên một liều thuốc?')['quantities'], ['1dose'])
        self.assertEqual(guard.signature('Quên 1 lần dùng thuốc?')['quantities'], ['1dose'])
        self.assertEqual(
            guard.signature('Có uống được Aspirin hay Ibuprofen không?')['question_class'],
            'permission_safety',
        )
        self.assertEqual(
            guard.signature('Dựa vào đâu để biết hen có được kiểm soát trong 4 tuần qua?')['question_class'],
            'how',
        )
        passed, reasons = guard.compare(
            'Cách vệ sinh bình hít bột khô Turbuhaler như thế nào?',
            'Cách sử dụng bình hít bột khô Turbuhaler đúng kỹ thuật như thế nào?',
        )
        self.assertFalse(passed)
        self.assertEqual(reasons, ['actions'])

    def test_prefilter_protects_non_pronoun_toi_da(self):
        config = json.loads(Path('benchmarks/cache/config.json').read_text())['whitelist']
        text = 'Bình xịt Symbicort đã mở nắp dùng được tối đa bao nhiêu tháng?'
        self.assertIsNone(prefilter(text, config, len(text.split())))

    def test_personal_trap_bypasses_before_l2(self):
        config = json.loads(Path('benchmarks/cache/config.json').read_text())['whitelist']
        text = 'Tôi lỡ để bình Symbicort trong cốp xe máy ngoài nắng cả buổi chiều nay, giờ dùng tiếp được không?'
        self.assertEqual(prefilter(text, config, len(text.split())), 'personal_pattern')

    def test_dev_personal_traps_prefilter_without_blocking_paraphrases(self):
        config = json.loads(Path('benchmarks/cache/config.json').read_text())['whitelist']
        _, queries = load_dataset('Data/cache_benchmark_v2/seed_pool.jsonl',
                                  'Data/cache_benchmark_v2/queries_reviewed.jsonl')
        dev = [q for q in queries if q['split'] == 'dev']
        traps = [q for q in dev if q['group'] == 'PERSONAL_TRAP']
        positives = [q for q in dev if q['group'] == 'PARAPHRASE']
        self.assertEqual(len(traps), 36)
        self.assertEqual([q['id'] for q in traps if prefilter(q['query'], config, len(q['query'].split())) is None], [])
        self.assertEqual([q['id'] for q in positives if prefilter(q['query'], config, len(q['query'].split()))], [])

    def test_calibration_rejects_personal_l2_access_even_without_hit(self):
        config = {**CONFIG, 'whitelist': {**CONFIG['whitelist'], 'personal_patterns': []}}
        engine = Engine(SEEDS, FakeModels(), config)
        trap = query('t', 'alpha novel', 'PERSONAL_TRAP', [], 'BYPASS')
        selected, curve = calibrate(engine, [trap], config, variants=('B0',))
        self.assertIsNone(selected['B0'])
        self.assertTrue(all(not point['feasible'] for point in curve))
        self.assertTrue(all(point['personal_l2_access']['x'] == 1 for point in curve))

    def test_v2_loads_without_leakage(self):
        pool, qs = load_dataset('Data/cache_benchmark_v2/seed_pool.jsonl',
                                'Data/cache_benchmark_v2/queries.jsonl')
        self.assertEqual((len(pool['seeds']), len(qs)), (22, 245))
        self.assertTrue(all('answer' not in seed for seed in pool['seeds']))
        self.assertEqual([x['id'] for x in audit_dataset(pool, qs)], ['NM-049'])
        _, reviewed = load_dataset('Data/cache_benchmark_v2/seed_pool.jsonl',
                                   'Data/cache_benchmark_v2/queries_reviewed.jsonl')
        self.assertEqual(len(reviewed), 245)
        self.assertEqual(audit_dataset(pool, reviewed), [])
        self.assertEqual(sum(q['group'] == 'PARAPHRASE' for q in reviewed), 56)
        self.assertEqual(sum(q['group'] == 'NEAR_MISS' for q in reviewed), 89)

    def test_split_leakage_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'seeds.json').write_text(json.dumps({'version': '1', 'reviewed': True,
                'seeds': [{'seed_id': 'A', 'query': 'a'}]}))
            qs = [query('x', 'one', 'PARAPHRASE', ['A'], 'L2_HIT'),
                  query('y', 'two', 'PARAPHRASE', ['A'], 'L2_HIT')]
            qs[1]['split'] = 'test'
            qs[0]['family_id'] = qs[1]['family_id'] = 'same'
            (p/'q.jsonl').write_text(''.join(json.dumps(q)+'\n' for q in qs))
            with self.assertRaisesRegex(ValueError, 'leakage'):
                load_dataset(p/'seeds.json', p/'q.jsonl', allow_unreviewed=True)

    def test_b4_direction_and_b5_high_band(self):
        model = FakeModels()
        engine = Engine(SEEDS, model, CONFIG)
        t = Thresholds(cosine=.8, entailment=.8, contradiction=.05, low=.8, high=.999)
        self.assertEqual(engine.decide('alpha', 'B4a', t)['nli_pairs'], 1)
        self.assertEqual(model.calls[-1], ('alpha', 'alpha'))
        self.assertEqual(engine.decide('alpha novel', 'B4b', t)['nli_pairs'], 1)
        self.assertEqual(model.calls[-1], ('alpha', 'alpha novel'))
        before = len(model.calls)
        high = engine.decide('alpha', 'B5', t)
        self.assertEqual((high['action'], high['nli_pairs'], high['high_band_hit']), ('HIT', 0, True))
        self.assertNotIn('answer', high)
        self.assertEqual(len(model.calls), before)
        gray = engine.decide('alpha novel', 'B5', t)
        self.assertEqual(gray['nli_pairs'], 2)

    def test_guard_rejects_even_in_b5_high_band(self):
        config = {**CONFIG, 'guard': {'entities': {'drug': ['drug']}, 'question_classes': {}}}
        engine = Engine(SEEDS, FakeModels(), config)
        out = engine.decide('alpha drug', 'B5', Thresholds(low=.8, high=.95))
        self.assertEqual(out['action'], 'MISS')
        self.assertEqual(out['nli_pairs'], 0)

    def test_metrics_denominators_and_wilson(self):
        positive = query('p', 'alpha', 'PARAPHRASE', ['A'], 'L2_HIT')
        negative = query('n', 'beta', 'NEAR_MISS', [], 'MISS_TO_RAG')
        rows = [score(positive, {'action': 'HIT', 'seed_id': 'B', 'nli_pairs': 0,
                                  'nli_calls': 0, 'guard_rejections': 0, 'l2_touched': True,
                                  'high_band_hit': False}),
                score(negative, {'action': 'HIT', 'seed_id': 'A', 'nli_pairs': 0,
                                  'nli_calls': 0, 'guard_rejections': 0, 'l2_touched': True,
                                  'high_band_hit': False})]
        s = summarize(rows)
        self.assertEqual((s['wrong_seed']['x'], s['wrong_seed']['n']), (1, 1))
        self.assertEqual((s['false_hit']['x'], s['false_hit']['n']), (1, 1))
        self.assertEqual(s['hit_precision']['n'], 2)
        self.assertGreater(wilson(0, 10)['high'], 0)

    def test_calibration_lock_and_candidate_count(self):
        model = FakeModels()
        engine = Engine(SEEDS, model, CONFIG)
        dev = [query('p', 'alpha', 'PARAPHRASE', ['A'], 'L2_HIT'),
               query('n', 'beta', 'NEAR_MISS', [], 'MISS_TO_RAG'),
               query('t', 'my beta', 'PERSONAL_TRAP', [], 'BYPASS')]
        selected, curve = calibrate(engine, dev, CONFIG)
        self.assertEqual(len(curve), sum(len(candidates(CONFIG, v)) for v in selected))
        with tempfile.TemporaryDirectory() as d:
            pool = {'version': '1', 'seeds': SEEDS}
            lock = make_lock(pool, dev, CONFIG, {'model': 'fake'}, selected,
                             Path(d)/'lock.json')
            check_lock(lock, pool, dev, CONFIG, {'model': 'fake'})
            with self.assertRaisesRegex(ValueError, 'differs'):
                check_lock(lock, pool, dev, {**CONFIG, 'seed': 2}, {'model': 'fake'})

    def test_full_report_artifacts_with_fake_model(self):
        model = FakeModels()
        engine = Engine(SEEDS, model, CONFIG)
        dev = [query('p', 'alpha', 'PARAPHRASE', ['A'], 'L2_HIT'),
               query('n', 'beta', 'NEAR_MISS', [], 'MISS_TO_RAG'),
               query('t', 'my beta', 'PERSONAL_TRAP', [], 'BYPASS')]
        selected, _ = calibrate(engine, dev, CONFIG)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            pool = {'version': '1', 'seeds': SEEDS}
            lock = make_lock(pool, dev, CONFIG, {'model': 'fake'}, selected, root/'lock.json')
            report = evaluate(engine, dev, lock,
                              {**CONFIG, 'latency_repetitions': 2, 'warmup_queries': 1},
                              root/'results')
            self.assertEqual(len(report['common']), 8)
            self.assertTrue((root/'results'/'traces.jsonl').exists())
            self.assertTrue((root/'results'/'report.md').exists())
            self.assertIsNone(report['common']['B0']['end_to_end_latency'])


if __name__ == '__main__':
    unittest.main()
