import unittest

def luminance(hex_color):
    values=[int(hex_color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in values]
    return sum(v*w for v,w in zip(linear,(0.2126,0.7152,0.0722)))

class ContrastTests(unittest.TestCase):
    def test_reading_palette_meets_normal_text_contrast(self):
        for text,background in [('#202735','#ffffff'),('#515d6f','#ffffff'),('#626d7d','#ffffff'),('#5142a0','#ffffff'),('#515d6f','#f6f7fa'),('#715526','#fff8ec'),('#ffffff','#5142a0')]:
            light,dark=sorted([luminance(text),luminance(background)],reverse=True)
            self.assertGreaterEqual((light+0.05)/(dark+0.05),4.5,(text,background))

if __name__=='__main__':unittest.main()
