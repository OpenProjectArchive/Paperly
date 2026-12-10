import importlib.util
import unittest
import json
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('collector',Path(__file__).resolve().parents[1]/'scripts'/'collect.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)

class CollectionTests(unittest.TestCase):
    def test_new_program_is_checked_before_stale_proceedings_year(self):
        home='<a href="/paper_files/paper/2025/vol38-main-conference">2025 Main Conference</a>'
        expected=([{'title':'2026 official paper'}],{'year':2026})
        with patch.object(c,'YEAR',2026),patch.object(c,'get',return_value=home),patch.object(c,'neurips_program',return_value=expected) as program:
            self.assertEqual(c.proceedings('https://proceedings.neurips.cc/','NeurIPS',{}),expected)
            program.assert_called_once_with(2026)

    def test_program_deduplicates_presentations_and_preserves_tracks(self):
        index='https://neurips.cc/virtual/2026/papers.html'
        program='/static/virtual/data/neurips-2026-orals-posters.json'
        abstracts='/static/virtual/data/neurips-2026-abstracts.json'
        def row(pid,forum,group,presentation='poster'):
            return {'id':pid,'name':'A real accepted paper','visible':True,'decision':'Accept (poster)',
                    'virtualsite_url':f'/virtual/2026/{presentation}/{pid}',
                    'paper_url':'https://openreview.net/forum?id='+forum,
                    'sourceurl':'https://openreview.net/group?id=NeurIPS.cc/2026/'+group,
                    'authors':[{'fullname':'Actual Author'}]}
        events=[row(1,'same','Conference'),row(2,'same','Conference','oral'),row(3,'data','Evaluations_and_Datasets_Track'),row(4,'unknown','Unknown_Track')]
        pages={index:'<title>NeurIPS 2026 Papers</title><script>start("'+program+'",true,"'+abstracts+'",true)</script>',
               'https://neurips.cc'+program:json.dumps({'count':4,'results':events,'next':None}),
               'https://neurips.cc'+abstracts:json.dumps({'1':'Actual abstract'})}
        with patch.object(c,'get',side_effect=lambda url:pages[url]):rows,info=c.neurips_program(2026)
        self.assertEqual(len(rows),3)
        self.assertEqual(info['event_count'],4)
        self.assertEqual({r['publications'][0]['track'] for r in rows},{'Main','Evaluations & Datasets','Unspecified'})
        self.assertTrue(all(r['publications'][0]['evidence']=='official-program' for r in rows))
        self.assertTrue(all(c.status_for(r['publications'])=='accepted' for r in rows))
        self.assertTrue(any(r['abstract']=='Actual abstract' for r in rows))

    def test_program_rejects_wrong_year_and_incomplete_response(self):
        with patch.object(c,'get',return_value='<title>NeurIPS 2025 Papers</title>'):
            with self.assertRaises(LookupError):c.neurips_program(2026)
        html='<title>NeurIPS 2026 Papers</title><script>start("/neurips-2026-orals-posters.json")</script>'
        with patch.object(c,'get',side_effect=[html,json.dumps({'count':5,'results':[]})]):
            with self.assertRaises(RuntimeError):c.neurips_program(2026)

    def test_science_and_neuroai_are_distinct(self):
        self.assertIn('AI4Science',c.classify_topics('Protein design with generative models'))
        self.assertNotIn('NeuroAI',c.classify_topics('Protein design with generative models'))
        self.assertIn('NeuroAI',c.classify_topics('Brain decoding from EEG signals'))
        self.assertNotIn('AI4Science',c.classify_topics('Brain decoding from EEG signals'))
        self.assertNotIn('NeuroAI',c.classify_topics('Neural networks for image classification'))

    def test_vlm_is_not_a_rename_of_all_computer_vision(self):
        self.assertIn('VLM',c.classify_topics('Vision-language models for visual question answering'))
        self.assertNotIn('VLM',c.classify_topics('Image segmentation with diffusion models'))
        self.assertIn('Audio',c.classify_topics('Speech recognition and text-to-speech synthesis'))

    def test_icml_workshop_volume_is_not_main_proceedings(self):
        base='https://proceedings.mlr.press/'
        home='<li><a href="v999/">Volume 999</a> Proceedings of ICML 2022 Workshop on Something</li><li><a href="v162/">Volume 162</a> Proceedings of ICML 2022</li>'
        listing='<div class="paper"><p class="title">A main conference paper</p><p class="links"><a href="paper.html">abs</a></p></div>'
        pages={base:home,base+'v162/':listing}
        with patch.object(c,'get',side_effect=lambda url:pages[url]):
            rows,meta=c.pmlr(2022)
        self.assertEqual(len(rows),1)
        self.assertEqual(meta['collection_url'],base+'v162/')
        self.assertEqual(rows[0]['publications'][0]['track'],'Main')

    def test_neurips_main_conference_is_selected_over_creative_track(self):
        host='https://proceedings.neurips.cc/'
        home='<a href="/paper_files/paper/2025/vol38-main-conference">2025 Main Conference</a><a href="/paper_files/paper/2025">2025 Creative AI</a>'
        listing='<li><a href="/paper_files/paper/2025/hash/abc-Abstract-Conference.html">Main paper</a><i>A. Author</i></li>'
        pages={host:home,host+'paper_files/paper/2025/vol38-main-conference':listing}
        with patch.object(c,'get',side_effect=lambda url:pages[url]):
            rows,_=c.proceedings(host,'NeurIPS',{host+'paper_files/paper/2025/hash/abc-Abstract-Conference.html':{'abstract':'Already collected'}},2025)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['title'],'Main paper')

    def test_same_arxiv_revision_preserves_saved_id_and_first_seen(self):
        old=c.paper('Original title','https://arxiv.org/abs/2601.00001','arXiv','arXiv',2026,abstract='Old',date='2026-01-01',arxiv_id='2601.00001')
        old.update(id='stable-paper',first_seen='2026-01-01T00:00:00Z')
        revised=c.paper('Updated title','https://arxiv.org/abs/2601.00001','arXiv','arXiv',2026,abstract='Revised',date='2026-01-05',arxiv_id='2601.00001',change='revision')
        result=c.merge_paper(old,revised)
        self.assertEqual(result['id'],'stable-paper')
        self.assertEqual(result['first_seen'],old['first_seen'])
        self.assertEqual(result['title'],'Updated title')
        self.assertEqual(result['abstract'],'Revised')

    def test_conference_does_not_erase_known_abstract_or_announce_date(self):
        old=c.paper('A shared paper','https://arxiv.org/abs/2601.00001','arXiv','arXiv',2026,abstract='Original abstract',date='2026-01-01')
        accepted=c.paper('A shared paper','https://proceedings.iclr.cc/paper/1','ICLR','ICLR',2026,precision='year')
        result=c.merge_paper(old,accepted)
        self.assertEqual(result['published'],'2026-01-01')
        self.assertEqual(result['abstract'],'Original abstract')
        self.assertEqual(set(result['venues']),{'ICLR','arXiv'})
        self.assertEqual(result['conference_url'],accepted['url'])

    def test_missing_publication_date_stays_unknown(self):
        p=c.paper('A conference paper','https://example.org/paper','ICML','ICML',2026,precision='year')
        self.assertEqual(p['published'],'')
        self.assertEqual(p['date_precision'],'year')

    def test_title_match_without_authorship_is_not_enough(self):
        self.assertFalse(c.same_authorship({'authors':['Alice Smith']},{'authors':['Bob Jones']}))
        self.assertFalse(c.same_authorship({'authors':['Alice Smith']},{'authors':[]}))
        self.assertTrue(c.same_authorship({'authors':['Alice Smith','Jane Brown']},{'authors':['Jane Brown, Alice Smith']}))

    def test_publication_history_keeps_year_and_track_evidence(self):
        a=c.paper('Shared work','https://example.org/2020','ICLR','ICLR',2020,authors=['Alice Smith'],track='Main')
        b=c.paper('Shared work','https://example.org/2026','ICLR','ICLR',2026,authors=['Alice Smith'],track='Workshop')
        result=c.merge_paper(a,b)
        self.assertEqual(len(result['publications']),2)
        self.assertEqual({(r['year'],r['track']) for r in result['publications']},{(2020,'Main'),(2026,'Workshop')})

    def test_rss_announcement_and_replacement_are_not_fabricated(self):
        xml='''<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><pubDate>Wed, 09 Dec 2026 00:00:00 -0500</pubDate><item><title>Revised model</title><link>https://arxiv.org/abs/2612.00001</link><description>arXiv:2612.00001v2 Announce Type: replace Abstract: A revised study.</description><dc:creator>A. Author</dc:creator></item></channel></rss>'''
        with patch.object(c,'get',return_value=xml),patch.object(c.time,'sleep'):
            rows,_=c.rss()
        self.assertEqual(rows[0]['published'],'2026-12-09')
        self.assertEqual(rows[0]['change'],'revision')
        self.assertEqual(rows[0]['authors'],['A. Author'])
        self.assertEqual(rows[0]['date_label'],'공개 알림일')

if __name__=='__main__':unittest.main()
