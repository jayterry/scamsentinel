"""Extract the two supplied local documents; never modify the live DAI corpus.

Annotations below are editorial summaries, not source quotations or risk labels.
Payload and offsets are lossless slices of the decoded JSON content string.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


BOOK = '樂齡學習系列教材45：媒體素養核心課程教案—預防詐騙「真查停」.json'
BOUNDARY = re.compile(r'(?P<id>\d{1,3}),(?P<title>[^,\r\n]+),(?P<date>\d{4}/\d{2}/\d{2} \d{2}:\d{2}),')

# Per-article summaries preserve the source's stance. No synthetic SMS are made.
ANNOTATIONS = '''1|冒用證券公司寄送實體信；原文未提供信件完整內容
2|冒用台電未繳電費通知；文中指出當時不以網址要求繳費
3|假貸款以免照會、快速撥款等話術吸引申請；要求加 LINE 並在撥款前支付財力證明金或公證費
4|假客服先透露交易個資取得信任；以誤設會員或分期為由要求操作金融工具或交付敏感資料
5|假冒紓困調查網站；要求登錄個人資料
6|假住宿客服以操作錯誤為由；要求以 ATM、轉帳或遊戲點數解除分期
7|假冒衛福部通知紓困款；文中所述疫情紓困措施有截止日期
8|假書店客服透露購書資料；以會員或訂單設定錯誤要求操作 ATM、網銀或購買點數
9|假捐款客服透露捐款資料；以金額或定期設定錯誤要求個資或轉帳
10|假書店客服以訂單或會員錯誤為由；要求操作 ATM、網銀或購買點數
11|假冒高鐵寄送相近名稱的郵件；以免費車票或回饋誘導點擊連結
12|盜用工研院名義與照片；宣稱販售該院研發的醫療用品
13|冒用拼圖商家；以門市熄燈與低價商品刊登一頁式廣告
14|假冒 CACO 客服解除分期付款；僅有標題式內容，缺少具體行動描述
15|冒用檢警身分；透過 LINE 或傳真通知、要求監管帳戶或電話筆錄
16|以涉嫌不法或欠費為由假冒公務員；要求交付存款或將現金放在指定地點
17|疫苗接種消息須向發訊單位確認；文中區分攜帶證件與要求借用或寄出證件
18|冒用機關署徽與刑案話術；要求監管帳戶、現金、存簿或金融卡密碼
19|文中警示假冒銀行訊息及變動網址；缺少完整訊息與具體流程
20|假冒機關或團體募款；藉公益名義索取金錢
21|以節慶免費贈品為誘因；誘導填寫個資或透過社群連結互動
22|冒用品牌贈送保溫杯；要求填問卷並分享親友取得贈獎
23|冒用警政署 LINE 帳號；涉及當時的官方帳號識別規則
24|假冒薪資調查提供津貼；要求加 LINE 並上傳身分證正反面
25|以藍勾勾辨識官方粉絲專頁的歷史宣導；只有標題式內容
26|澄清宅配通不使用特定名稱寄信；只有標題式內容
27|以包裹違規退回及核對地址為由的簡訊警示；只有標題式內容
28|澄清地震影片不可開啟的轉傳謠言；只有標題式內容
29|通知透過健保快易通 APP 更正口罩實名制資料；缺少驗證細節
30|口罩一頁式購物詐騙警示；只有標題式內容
31|以防止 LINE 帳號被盜要求點擊網址；只有標題式內容
32|假冒粉絲專頁免費送口罩；要求留言分享、私訊或填問卷取得個資
33|假冒品牌抽獎與高額禮券；蒐集個資或要求掃描 QR Code 加好友
34|冒用品牌蒐集消費者個資；原文只留下澄清網址占位符
35|以免費熱門電影引流；假影音網站用於釣取 LINE 帳號
36|免費抽貼圖的警示；只有標題式內容
37|以簡訊連結查詢包裹進度的警示；只有標題式內容
38|假雙11贈送 LINE Point 活動；要求輸入電子郵件帳號與密碼
39|原文澄清特定政治獻金帳戶確為競選辦公室提供；匯款仍須核對專戶
40|領包裹送手機的警示；只有標題式內容
41|少數幸運兒獲獎的警示；只有標題式內容
42|以快遞通知導向假宅配網站；要求安裝 APK 或輸入帳號密碼
43|冒用中華郵政發布中獎訊息；仿造網頁要求提供個資或支付
44|假冒車廠節慶送車活動；誘導留言互動及留下個資
45|冒用中油節慶加油券活動；利用品牌名稱與 LINE 訊息取得個資
46|以虛構機關名稱寄送年金繳費通知；原文區分正式業務承辦機關
47|假免費貼圖活動蒐集粉絲或帳號資訊；原文亦說明僅加入群組不代表個資已被盜取
48|冒稱警政署發布一律掛斷或刪除的防詐規則；原文明確澄清部分規則不適用
49|假冒中油優惠券活動；要求加好友、按讚或分享
50|冒稱醫管局發布喝溫水抗流感通知；原文澄清該醫療說法
51|旅遊業者以免團費招攬；原文澄清實際費用與補助背景
52|按兩次 ATM 取消鍵可防側錄的說法遭澄清；同篇另提醒求職前寄金融卡存簿的風險
53|將國外冒充官員敲門警告轉傳為本地事件；原文提醒查證
54|紅燈右轉罰款金額的歷史謠言澄清；不作為現行法規依據
55|假冒中油節慶贈券；要求完成任務或分享好友
56|接特定電話即須支付高額費用的轉傳說法；原文標示為謠言
57|假免費貼圖活動以午夜截止製造急迫感；下載前要求分享給十位好友
58|問路割臉犯罪傳言；原文標示為謠言
59|撥指定號碼即可獲普遍免費保護的說法遭澄清；原文指出當時服務有電信用戶限制
60|迷藥名片傳言冒稱警政署165提醒；原文明確否認發送此訊息
61|假借換作業誘拐兒童的傳言；原文標示為謠言
62|假冒中油母親節贈券；要求分享連結
63|假冒郵局通知帳戶疑遭冒領；來電者可能掌握個資，原文要求掛斷後自行查證
64|回撥境外電話即被複製資料的傳言遭澄清；同篇另提醒假客服要求操作 ATM 的風險
65|假冒捷運帳號與標誌；以分享 LINE 抽定期票引流
66|原文澄清特定行政執行傳繳通知為真；不能據此認定所有類似通知皆真
67|假冒中油官方帳號與商標；領券條件要求分享至群組或多位好友
68|假免費貼圖與禮券活動；偽裝官方標章誘導加入帳號
69|原文確認當年的台電節電活動存在；參加方式仍須經官方管道確認
70|早安圖片必然暗藏釣魚程式的轉傳說法；原文澄清為謠言
71|網購面交綁架的轉傳說法；原文指出與當時查證情況不符
72|加油時收到迷藥名片的犯罪傳言；原文澄清為國外謠言轉化
73|假冒鐵路官方帳號；以購物金、禮券、貼圖吸引加入並騙取個資
74|假冒商家帳號與商標贈券；要求轉傳給指定人數
75|假冒好市多帳號贈送抵用金；要求分享至好友或群組
76|假 LINE 週年免費貼圖活動；誘導加入非官方帳號
77|假健保或電信語音通知；以異常或欠費轉接假冒檢警
78|商品明顯低於市價；倒數時間持續重置；只接受貨到付款；缺少有效聯絡資訊；網頁只售單項商品
79|假冒電信催繳電話費；連結至匯款或監管帳戶話術
80|原文確認當年的台電節電獎勵活動存在；不能延伸認證今日同名活動或連結
81|原文澄清當時中華郵政續卡通知；不能延伸認證所有續卡訊息
82|原文澄清特定健保費繳款單；不能把超商條碼當作所有通知真實的充分條件
83|隨機發放含追蹤器鑰匙圈的犯罪傳言；原文標示為歷史謠言
84|原文區分官方 APP 內認證與他人索取驗證碼；不能把所有綁定手機操作視為帳號盜用
85|按電話選項即扣款三千元的傳言；原文區分商家資料核對服務
86|聞推銷香皂會昏倒的犯罪傳言；冒稱旅行社與警察提醒要求轉傳
87|輸錯對方帳戶密碼三次可追回款項的錯誤防詐傳言；原文明確否定
88|投資廣告冒用媒體、名人或其他粉專身分；以贈書、飆股等誘因引導至投資 LINE 帳號或群組
89|投資廣告以證券、書店、周刊或隨機名稱粉專偽裝；內容主要為歷史態樣統計'''

NORMAL = {29,39,66,69,80,81,82}
RUMOR = {28,48,50,51,53,54,56,58,59,60,61,70,71,72,83,86,87}
MIXED = {17,47,52,64,84,85}
GUIDANCE = {25}
THIN = {1,14,19,25,26,27,28,29,30,31,36,37,40,41}

# Exact span starts/ends in decoded pages. The excluded text remains in sources.json
# via source locations and a page disposition manifest, not in retrieval payloads.
BOOK_SPANS = [
    (9, '1. 認識', None, '簡訊與電子郵件連結查證', 'verification_guidance',
     ['陌生簡訊或 Email 連結需查證', '不隨意安裝應用程式']),
    (10, '●說明：案例分享', '10 分鐘 講述法', '通行費未繳釣魚連結', 'fraud_warning',
     ['以通行費未繳通知誘導點擊連結', '誘導輸入個資或信用卡資料']),
    (11, '●練習：一起當偵探', '20 分鐘 示範法', '停車費與交通罰鍰釣魚訊息', 'fraud_warning',
     ['以停車費或交通罰鍰為通知主題', '以假跳轉網址冒充政府網址']),
    (13, '1. 比較', '假公務機關人員—', '假冒公務機關與獨立查證', 'verification_guidance',
     ['陌生來電宣稱涉及刑案或出示疑似公文', '掛斷後自行向所屬機關查證']),
    (14, '●告知學習目標', '●引起注意', '假檢警監管帳戶', 'fraud_warning',
     ['以監管帳戶為由要求交付資產']),
    (15, '問 1：', '問 2：', '假檢察官索取個資與帳戶', 'teaching_scenario',
     ['自稱檢察官以辦案為由索取個人資訊及銀行帳號', '教材要求先查證對方身分']),
    (16, '問 7：', '問 8：', '假健保轉接檢警與偽造公文', 'teaching_scenario',
     ['假稱身分被冒用並協助轉接警察', '以偵查不公開要求勿告知親友', '以傳真或 LINE 偽造公文取信']),
    (17, '1. 辨識', None, '假親友借錢與匯款', 'fraud_warning',
     ['以親友或鄰居身分裝熟問候後借錢', '要求透過其他管道向本人查證']),
    (18, '●說明：案例分享', '20 分鐘', '假親友與 AI 變臉', 'fraud_warning',
     ['假冒熟悉親友噓寒問暖後借錢', '教材提到 AI 變臉但未提供完整辨識方法']),
    (21, '1. 認識', '假網路購物停、看、查—', '一頁式購物廣告與衝動付款', 'verification_guidance',
     ['價格便宜、限時限量或誇大廣告需查證', '不能因優惠就急於提供資料或刷卡']),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, default=Path('datasets/knowledge_draft'))
    args = parser.parse_args()
    inputs, sources = {}, []
    for name in ('165.json', BOOK):
        path = args.source_dir / name
        raw = path.read_bytes()
        data = json.loads(raw.decode('utf-8-sig'))
        inputs[name] = data
        sources.append({'file':str(path.resolve()), 'sha256':sha(raw),
                        'metadata':{k:v for k,v in data.items() if k != 'content'},
                        'content_characters':len(data['content']),
                        'url_placeholders':data['content'].count('[url]')})
    annotations = {int(line.split('|',1)[0]):line.split('|',1)[1].split('；')
                   for line in ANNOTATIONS.splitlines()}
    content = inputs['165.json']['content']
    matches = list(BOUNDARY.finditer(content))
    assert [int(m['id']) for m in matches] == list(range(1,90)), 'Source boundaries changed; inspect before extracting'
    assert set(annotations) == set(range(1,90))
    records = []

    def entry(rid, topic, kind, features, name, start, end, locator, published):
        payload = inputs[name]['content'][start:end]
        flags = []
        if '[url]' in payload:
            flags.append('original_urls_missing')
        if '[IMAGE]' in payload:
            flags.append('image_content_unavailable')
        if name == BOOK:
            flags += ['pdf_text_layout_artifacts', 'license_metadata_conflict']
        return {'id':rid, 'topic':topic, 'type':kind, 'features':features,
                'features_origin':'assistant_editorial_extraction',
                'payload':payload, 'payload_kind':'source_excerpt_not_incoming_message',
                'source':{'file':name, 'title':inputs[name]['title'], 'locator':locator,
                          'published_at':published, 'modified_time':inputs[name].get('modified_time'),
                          'content_start':start, 'content_end':end,
                          'payload_sha256':sha(payload.encode('utf-8'))},
                'applicability':['僅支援原文所述手法或歷史事件，不認證待審訊息的發送者與網址。',
                                 '宣導中的引用話術、否定與澄清須一起解讀；相似主題不等於詐騙。',
                                 '活動、政策、電話、帳號認證方式與機構服務現況尚未外部查證。'],
                'quality_flags':flags, 'review_status':'pending_human_review',
                'retrieval_enabled':False}

    for i,m in enumerate(matches):
        n = int(m['id'])
        end = matches[i+1].start() if i+1 < len(matches) else len(content)
        kind = ('legitimate_event_clarification' if n in NORMAL else 'rumor_correction' if n in RUMOR
                else 'mixed_guidance' if n in MIXED else 'verification_guidance' if n in GUIDANCE
                else 'fraud_warning')
        r = entry(f'165-{n:03}', m['title'], kind, annotations[n], '165.json', m.end(), end,
                  {'record_id':n}, datetime.strptime(m['date'],'%Y/%m/%d %H:%M').isoformat())
        if n in THIN or len(r['payload'].strip()) < 65:
            r['quality_flags'].append('limited_detail_or_title_only')
        if kind == 'legitimate_event_clarification':
            r['applicability'].append('歷史正常事件澄清不是正常訊息樣本，也不是同名活動永久白名單。')
        if kind == 'rumor_correction':
            r['applicability'].append('錯誤訊息不必然是金錢或個資詐騙；不可直接作為高威脅標籤。')
        if n in {23,25,44,45,47,49,55,57,62,67,68,74,75}:
            r['quality_flags'].append('historical_account_or_badge_rule')
        if n in {66,82}:
            r['quality_flags'].append('source_contains_overbroad_barcode_assurance')
        records.append(r)

    book = inputs[BOOK]['content']
    page_matches = list(re.finditer(r'--- Page (\d+) ---', book))
    pages = {int(m[1]): (m.end(),page_matches[i+1].start() if i+1<len(page_matches) else len(book))
             for i,m in enumerate(page_matches)}
    for page, begin, until, topic, kind, features in BOOK_SPANS:
        pstart, pend = pages[page]
        text = book[pstart:pend]
        start = pstart + text.index(begin)
        end = book.index(until, start, pend) if until else pend
        r = entry(f'education-p{page:02}',topic,kind,features,BOOK,start,end,
                  {'json_page_marker':page,'printed_page':page-1},'2025-04')
        r['applicability'].append('教材中的教學情境不代表真實案件或原始詐騙簡訊。')
        records.append(r)

    # Validate exact provenance, complete article coverage, and no fabricated offsets.
    assert len(records) == 99 and len({r['id'] for r in records}) == 99
    for r in records:
        s = r['source']
        assert r['payload'] and r['features'] and r['topic']
        assert inputs[s['file']]['content'][s['content_start']:s['content_end']] == r['payload']
        assert sha(r['payload'].encode('utf-8')) == s['payload_sha256']
        assert not r['retrieval_enabled']
    reconstructed = content[:matches[0].start()] + ''.join(m.group(0)+r['payload'] for m,r in zip(matches,records[:89]))
    assert reconstructed == content, 'Article split lost content'

    manifest = {'schema_version':'1.0', 'generated_at':datetime.now(timezone.utc).isoformat(),
                'sources':sources, 'counts':{'total':len(records), '165':89, 'education':10,
                                          'types':dict(Counter(r['type'] for r in records)),
                                          'quality_flags':dict(Counter(f for r in records for f in r['quality_flags']))},
                'validation':{'source_payload_slices':'passed', 'unique_ids':'passed',
                              '165_sequence_1_to_89':'passed', '165_lossless_reconstruction':'passed'},
                'book_page_disposition':[{'page':p,'disposition':'selected_excerpt' if p in {x[0] for x in BOOK_SPANS}
                                         else 'not_selected_curriculum_references_or_no_additional_complete_rule'} for p in pages],
                'notes':['未修改正式案例庫，未執行模型評估或500次驗收。',
                         '來源的 token 欄位是原始 metadata，未視為實際 tokenizer 計數。',
                         '教材 JSON license 為 SAITDL-1.0，正文第25頁另記載 CC 姓名標示─非商業性─禁止改作 2.5 臺灣；保留差異，未判定適用授權。',
                         '來源文件未在網路重新驗證；日期保留原文件精度。']}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename,data in [('knowledge.json',records),('manifest.json',manifest)]:
        (args.output_dir/filename).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest['counts'],ensure_ascii=False,indent=2))
    print('PROVENANCE_VALIDATION_PASSED')


if __name__ == '__main__':
    main()
