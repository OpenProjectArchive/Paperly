import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('collector',Path(__file__).resolve().parents[1]/'scripts'/'collect.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)

class CollectionTests(unittest.TestCase):
    def test_neurips_main_conference_is_selected_over_creative_track(self):
        host='https://proceedings.neurips.cc/'
        home='<a href="/paper_files/paper/2025/vol38-main-conference">2025 Main Conference</a><a href="/paper_files/paper/2025">2025 Creative AI</a>'
        listing='<li><a href="/paper_files/paper/2025/hash/abc-Abstract-Conference.html">Main paper</a><i>A. Author</i></li>'
        pages={host:home,host+'paper_files/paper/2025/vol38-main-conference':listing}
        with patch.object(c,'get',side_effect=lambda url:pages[url]):
            rows,_=c.proceedings(host,'NeurIPS',{'mainpaper':{'abstract':'Already collected'}})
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

    def test_rss_announcement_and_replacement_are_not_fabricated(self):
        xml='''<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><pubDate>Wed, 09 Dec 2026 00:00:00 -0500</pubDate><item><title>Revised model</title><link>https://arxiv.org/abs/2612.00001</link><description>arXiv:2612.00001v2 Announce Type: replace Abstract: A revised study.</description><dc:creator>A. Author</dc:creator></item></channel></rss>'''
        with patch.object(c,'get',return_value=xml),patch.object(c.time,'sleep'):
            rows,_=c.rss()
        self.assertEqual(rows[0]['published'],'2026-12-09')
        self.assertEqual(rows[0]['change'],'revision')
        self.assertEqual(rows[0]['authors'],['A. Author'])
        self.assertEqual(rows[0]['date_label'],'공개 알림일')

if __name__=='__main__':unittest.main()
