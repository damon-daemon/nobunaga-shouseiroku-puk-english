"""One-off: tl/names/extras.json (program name strings by address -> English) and tl/progstr/names.txt ("-": progstr
keeps them Japanese, the game copies them into person records)."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
rows = []


def seq(kind, va, words):
    for w in words:
        rows.append({'va': '%x' % va, 'as': kind, 'en': w})
        va += 4


def one(kind, **kw):
    for a, e in kw.items():
        rows.append({'va': a[1:], 'as': kind, 'en': e})


one('sur', x800d7b24='Princess', x800d7b38='Peasant', x800d7b70='Monk')
# generated officers: first kanji + end (secular readings / monk readings "en2")
A = 'Kazu Nori Yoshi Ori Ryō Take Hiro Sen Natsu Etsu Toyo Ken Yasu Masa Shige Yuki Hiko Maki Tomo Fumi'.split()
B = 'Wa Ten Ka Shoku Ryō Yū Haku Sen Ka Etsu Hō Ken Yū Shō Ju Sei Gen Kan Chi Bun'.split()
for i, (a, b) in enumerate(zip(A, B)):
    rows.append({'va': '%x' % (0x800d7c1c + 4 * i), 'as': 'first', 'en': a, 'en2': b})
seq('end', 0x800d7c6c, ['kichi', 'saku', 'bei'])
seq('end', 0x800d7c7c, 'zō suke hei nosuke ichi ji zō go roku shichi hachi ta'.split())
seq('end2', 0x800d7cac, 'sai tetsu mu an yo den un nen ken getsu shin ju jun kai chi'.split())
seq('giv', 0x800d8648, '''Akane Ake Beni Yukari Ai Aoi Midori Midori Aya Sakura Momo Kiku Fuji Tachibana Aoi Tsubaki Kaede Katsura Kiri
Azusa Shino Ran An Yuzu Asa Tsuta Satsuki Hana Hana Kozue Moe Kaori Kaoru Kaze Yuki Kasumi Kiri Tsuyu Nagisa Nami Shio
Migiwa Mio Tsuru Hotaru Chō Tsuki Hoshi Teru Hikari Hitomi Madoka Tamaki Tama Tama Takara Mari Kinu Nishiki Yumi Koto
Suzu Shiori Miyako Kyō Sato Yoshi Mi Rei Tae Miyabi Aya Yū Hide Yū Haruka Tomo Kiyo Shizu Shinobu Yui Yuki Fuku Hisa Kei
Megumi Masa Sakae Mitsu Nozomi Nozomi Yume Fumi Fumi Mai Uta Uta Uta Tomoe Fuse'''.split())
one('giv', x800d87d8='Yūgao', x800d87e0='Akashi', x800d87e8='Tamakazura', x800d87f0='Utsusemi', x800d87f8='Fujitsubo',
    x800d8800='San-no-miya', x800d8808='Rokujō', x800d8810='Suetsumu', x800d8818='Botan')
# event people: family + given halves as the game copies them (empty second half: one word)
one('sur', x800d9884='Muhen', x800d9890='Frois', x800d98a4='Inoko', x800d98b4='Komaki', x800d98c4='Ōuchi', x800d98d4='Date',
    x800d98e4='Nihonmatsu', x800d98f4='Kimura', x800d9904='Official', x800d9914='Tenshitsu', x800d992c='Takenaka',
    x800d9934='Saitō', x800d9944='Itō', x800d9954='Hara', x800d9964='Valignano', x800d997c='Tsubouchi', x800d9990='Tōdai-ji',
    x800d99a0='Seikai', x800d99b0='Isa', x800d99d0='Merchant', x800d99dc='Ashigaru', x800d9a18='Tokugawa', x800d9a28='Uesugi',
    x800d9a48='Inoko', x800d9a60='Yamashina', x800d9a78='Mōri', x800d9a88='Tokugawa', x800d9aa4='Okabe', x800d9acc='Maid',
    x800d9ae4='Kuwanomi-dera', x800d9af4='Mizoo', x800d9b04='Nankōbō', x800d9b20='Ōnishi', x800d9b38='Minamoto',
    x800d9b44='Numata', x800d9b54='Uesugi', x800d9b64='Nonaka')
one('giv', x800d9898='', x800d98ac='Hyōsuke', x800d98bc='Genta', x800d98cc='Sadatsuna', x800d98dc='Retainer', x800d98ec='Retainer',
    x800d98fc='Hitachi', x800d991c='Kōiku', x800d994c='Mancio', x800d995c='Martinho', x800d996c='', x800d9984='Sekisai',
    x800d9998='Monk', x800d99a8='Nyūdō', x800d9a20='Ieyasu', x800d9a30='Kenshin', x800d9a50='Hyōsuke', x800d9a68='Tokitsugu',
    x800d9a80='Shinsuke', x800d9a90='Ieyasu', x800d9aac='Mataemon', x800d9ad4='1', x800d9adc='2', x800d9aec='Abbot',
    x800d9afc='Shōbei', x800d9b0c='Tenkai', x800d9b28='Jūbei', x800d9b3c='Yoritomo', x800d9b4c='Sukemitsu', x800d9b5c='Kenshin',
    x800d9b6c='Shigemasa')
one('castle', x800d9a9c='Gifu', x800d9abc='Azuchi')
rows.sort(key=lambda r: r['va'])
open(ROOT + '/tl/names/extras.json', 'w', encoding='utf-8').write(
    '[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n]\n')
open(ROOT + '/tl/progstr/names.txt', 'w', encoding='utf-8').write(
    '# names the game copies into its records: kept Japanese in the program, English from tl/names (tools/namehook.py)\n'
    + ''.join('PROG:%s\t-\n' % r['va'] for r in rows))
print(len(rows))
