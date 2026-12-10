import unittest,sys,json,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collect as c
from signals import collect_signals
class SignalTests(unittest.TestCase):
    def entry(self,title='A popular unreviewed result',pid='2612.12345'):
        return {'paper':{'id':pid,'title':title,'authors':[{'name':'Real Author'}],'summary':'The actual paper abstract.','publishedAt':'2026-12-01T00:00:00Z','upvotes':900},'thumbnail':'https://example.org/figure.png'}
    def test_popularity_never_creates_acceptance(self):
        feed={'papers':[]};collect_signals(feed,[self.entry()]);self.assertEqual(feed['trending'][0]['publications'],[])
        self.assertEqual(feed['trending'][0]['signal']['upvotes'],900)
    def test_matching_title_without_authorship_does_not_link_conference(self):
        paper=c.paper('A popular unreviewed result','https://official.example/paper','NeurIPS','NeurIPS',2026,['Different Author']);paper['id']='existing'
        feed={'papers':[paper]};collect_signals(feed,[self.entry()]);self.assertEqual(feed['trending'][0]['publications'],[])
    def test_arxiv_identity_links_verified_existing_record(self):
        paper=c.paper('Earlier title','https://official.example/paper','NeurIPS','NeurIPS',2026,['Real Author']);paper.update(id='existing',arxiv_id='2612.12345')
        feed={'papers':[paper]};collect_signals(feed,[self.entry()]);self.assertEqual(feed['trending'][0]['id'],'existing');self.assertEqual(len(feed['trending'][0]['publications']),1)
    def test_failed_snapshot_keeps_last_successful_signals(self):
        feed={'papers':[]};collect_signals(feed,[self.entry()]);old=feed['trending'];collect_signals(feed,[])
        self.assertEqual(feed['trending'],old);self.assertEqual(feed['signals_status']['status'],'error')
    def test_collector_preserves_prior_signals_when_refresh_fails(self):
        paper=c.paper('An existing preprint','https://arxiv.org/abs/2612.12345','arXiv','arXiv',c.YEAR,['Real Author'],date=c.NOW.date().isoformat(),arxiv_id='2612.12345')
        paper.update(id='stable',sources=['arXiv'])
        previous={'papers':[paper],'sources':[],'collections':[],'trending':[{'id':'retained-signal','arxiv_id':'2612.00001'}],'signals_status':{'updated_at':'2026-01-01T00:00:00Z'}}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'data').mkdir();path=root/'data/feed.json';path.write_text(json.dumps(previous),encoding='utf-8')
            source=('arXiv','https://arxiv.org/',lambda:([dict(paper)],{'scope':'Test RSS'}))
            with patch.object(c,'ROOT',root),patch.object(c,'SOURCES',[source]),patch('signals.collect_signals',side_effect=lambda result:collect_signals(result,[])):
                c.main()
            result=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(result['trending'],previous['trending'])
            self.assertEqual(result['signals_status']['status'],'error')

    def test_eccv_requires_agreement_of_two_official_lists(self):
        rows=[{'url':'https://eccv.ecva.net/virtual/2026/poster/1'}]
        with patch.object(c,'official_program',return_value=(rows,{})),patch.object(c,'get',return_value='<a href="/virtual/2026/poster/2">Other paper</a>'):
            with self.assertRaises(RuntimeError):c.eccv_program(2026)
if __name__=='__main__':unittest.main()
