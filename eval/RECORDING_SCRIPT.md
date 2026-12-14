# Voice-note recording script

57 messages. Save each recording with the file name in the first column
(any format: `.ogg`, `.opus`, `.m4a`, `.mp3`, `.wav`). Say it the way a shop owner
would; small changes are fine, but write down what was actually said if a quantity,
product or size changes (`scripts/import_recordings.py --said` records that).

| File | Language | Type | Say this |
|---|---|---|---|
| vn_101 | Hindi | clean single | Bhaiya teen peti Nimbus Marie sau gram wala bhej do |
| vn_102 | English | clean single | Send 2 cases of Chamak liquid 1 litre |
| vn_103 | Hindi | clean single | Rasoi Raja kitchen king sau gram, do darjan |
| vn_104 | Hindi | clean single | Khet Fresh atta paanch kilo wala, das packet |
| vn_105 | English | clean single | Need 5 dozen Crispo butter biscuit 100 gram |
| vn_106 | Hindi | clean single | Tilak sunflower oil ek litre ki ek peti |
| vn_107 | Hindi | multi item | Do peti Chatpata bhujia 200 gram, ek peti moong dal 200 gram aur teen darjan Desi Swad mathri 40 gram |
| vn_108 | English | multi item | Please send 1 case Safedi powder 1 kg, 2 cases Safedi bar 150 gram and 1 case Chamak powder 500 gram |
| vn_109 | Hindi | multi item | Masala Mahal haldi 100 gram do darjan, mirch 100 gram do darjan, dhaniya 100 gram ek darjan |
| vn_110 | Hindi | multi item | Nimbus glucose 200 gram ek peti, Nimbus coconut 100 gram ek peti, aur Crispo jeera 200 gram ek peti |
| vn_111 | English | multi item | Order: 10 packets Khet Fresh basmati 5 kg, 20 packets poha 500 gram, 20 packets sooji 500 gram |
| vn_112 | Hindi | multi item | Kesar Glow haldi sabun 75 gram do peti aur Neelam neem 125 gram ek peti |
| vn_113 | Hindi | multi item | Desi Swad navratan 200 gram aur Chatpata aloo sev 200 gram bhej dena, aur ek peti chana dal 40 gram |
| vn_114 | English | multi item | 2 cases Suraj masala chai 250 gram and 1 case Suraj elaichi 500 gram |
| vn_115 | Hindi | aliases | Bhujia ke 10 wale packet, Chatpata wale, paanch ladi |
| vn_116 | Hindi | aliases | Marie ke dus rupaye wale Nimbus, chaar darjan |
| vn_117 | Hindi | aliases | Suraj ki laal packet wali chai paav kilo, ek peti |
| vn_118 | English | aliases | 1 case of the big Chamak powder, the 4 kilo bag |
| vn_119 | Hindi | aliases | Swarn ka 15 litre wala mungfali tel, do dabba |
| vn_120 | Hindi | aliases | Masala Mahal ka chai masala, chhota wala 50 gram, do darjan |
| vn_121 | Hindi | clean single | Rasoi Raja haldi 200 gram, paanch |
| vn_122 | Hindi | confusable | Neelam sabun do peti bhejo |
| vn_123 | English | confusable | 2 cases Crispo marie |
| vn_124 | Hindi | confusable | Desi Swad bhujia 400 gram ek peti aur Chatpata bhujia 400 gram ek peti |
| vn_125 | Hindi | confusable | Rasoi Raja mirch 200 gram ek peti |
| vn_126 | Hindi | confusable | Bhujia ek peti bhej do |
| vn_127 | Gujarati | gujarati | Swarn rai nu tel paanch litre vadu, be peti mokli dejo |
| vn_128 | Gujarati | gujarati | Nimbus Marie so gram na tran peti mokaljo |
| vn_129 | Gujarati | gujarati | Tilak kapasiya tel 15 litre na be dabba |
| vn_130 | Gujarati | gujarati | સૂરજ મસાલા ચા અડધો કિલો, એક પેટી મોકલજો |
| vn_131 | Gujarati | gujarati | Pahadi gold leaf chaa 250 gram, chaar darjan |
| vn_132 | Gujarati | gujarati | Khet Fresh besan ek kilo vadu, das packet ane basmati chokha ek kilo, das packet |
| vn_133 | Gujarati | gujarati | ચમક લિક્વિડ ૫૦૦ એમએલ બે પેટી |
| vn_134 | Hinglish | mixed language | Hello sir, Pahadi kadak dust 1 kg wala 1 case and Pahadi green tea 100 gram 2 dozen please |
| vn_135 | Gujarati + English | mixed language | Sir, Chatpata mixture 400 gram 1 peti ane Desi Swad mixture 200 gram 1 peti, aaje j joie |
| vn_136 | Hindi | mixed language | भैया, रसोई राजा धनिया पाउडर 100 ग्राम दो पेटी और रसोई राजा हल्दी 100 ग्राम एक पेटी |
| vn_137 | Hinglish | mixed language | Bhai urgent hai, 3 cases Safedi bar 250 gram aur 1 case Swarn groundnut oil 5 litre |
| vn_138 | Hinglish | mixed language | Glucose biscuit Nimbus wala 400 gram, 2 cases |
| vn_139 | Hindi | correction | Teen peti Nimbus Marie sau gram... nahi nahi, do peti hi bhejna |
| vn_140 | Hindi | correction | Masala Mahal jeera powder 100 gram ek peti, aur garam masala 200 gram, arre nahi, garam masala rehne do, sirf jeera |
| vn_141 | English | correction | 2 cases Crispo chocolate 200 gram, sorry I mean 400 gram |
| vn_142 | Gujarati | correction | Nimbus cream orange 200 gram ek peti, na na, be peti |
| vn_143 | Hindi | reorder | Pichli baar jaisa hi order bhej do |
| vn_144 | Gujarati | reorder | Gaya vakhat jevu j order mokli do |
| vn_145 | Hinglish | reorder | Same as last week, plus ek peti Crispo butter 200 gram extra |
| vn_146 | Hindi | short stock | Pahadi green tea aadha kilo ek peti |
| vn_147 | English | short stock | 1 case Swarn groundnut oil 1 litre |
| vn_148 | Hindi | short stock | Masala Mahal garam masala 100 gram ek peti aur haldi 50 gram ek peti |
| vn_149 | Hindi | over credit | Suraj premium kadak ek kilo wala, chaar peti |
| vn_150 | Gujarati | over credit | Pahadi kadak 500 gram ek peti mokli do |
| vn_151 | Gujarati | over credit | Swarn groundnut oil 15 litre wala aath dabba aur Tilak cottonseed 15 litre das dabba |
| vn_152 | Hindi | question | Suraj premium aadha kilo pe abhi koi scheme chal rahi hai kya? |
| vn_153 | Gujarati | question | Haldi sabun par koi offer chhe? |
| vn_154 | Hindi | short stock | Last time wala order repeat kar do |
| vn_155 | Hindi | question | Nimbus Marie sau gram pe koi scheme hai kya? |
| vn_156 | English | question | Is there any discount on Swarn 15 litre groundnut oil right now? |
| vn_157 | Gujarati | question | Safedi powder ek kilo par koi scheme chhe? |
