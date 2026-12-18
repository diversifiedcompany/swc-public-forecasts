import json, unittest
from pathlib import Path
import numpy as np
from captions import pages, voice_turn, current

class Captions(unittest.TestCase):
    def test_no_lost_words(self):
        for line in json.loads(Path(__file__).with_name('episode.json').read_text())['lines']+['cloud '*43,'Weather!','A '*130]:
            p=pages(line)
            self.assertEqual(' '.join(s for page in p for s in page).split(),line.split())
            self.assertTrue(all(len(page)<=2 and all(len(s)<=52 for s in page) for page in p))
    def test_asymmetric(self):
        line=' '.join(['Clouds']*10)+'. '+' '.join(['sunny']*9)+'.'
        sizes=iter([6*24000,2*24000])
        wave,cues=voice_turn(line,lambda s:(np.ones(next(sizes)),24000))
        self.assertEqual(len(wave)%960,0)
        self.assertEqual(len(cues),2)
        self.assertEqual(current(cues,149),cues[0][1])
        self.assertEqual(current(cues,150),cues[1][1])
        self.assertEqual(current(cues,203),cues[1][1])
    def test_silence_rejected(self):
        with self.assertRaises(ValueError):
            voice_turn('Hold',lambda s:(np.zeros(24000),24000))
    def test_tempo_and_intro(self):
        for rate in [.90,1.00,1.14]:
            cues=[[0,['a']],[144000,['b']]]
            f=85+round(150/rate)
            self.assertEqual(current(cues,(f-1-85)*rate),['a'])
            self.assertEqual(current(cues,(f+1-85)*rate),['b'])
