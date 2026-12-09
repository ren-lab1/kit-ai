"""Original v14 regression cases, against the new importable engine."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))

def run_regression():
    import json,re,random,contextlib,io
    import corrector_engine
    n=vars(corrector_engine)
    checks=0
    class FakeLex:
        valid=set(('привет я сегодня забыл позвонить тебе потому что был сильно занят на работе извини пожалуйста слушай вчера разговаривал с друзьями и мы решили выходных поедем поедим за город если конечно погода будет хорошая договаривался коллегами о встрече встречи но они не предупредили меня планы поменялись в итоге зря потратил время пришлось возвращаться домой поздравить отправил документ деньги оплатил оплатит оплатить встреча кот код новый новая письмо письма завтра утром друг здравствуйте тест организовать небольшую поездку знаю получится получиться ли у всех приехать некоторые ещё определились планами было бы здорово смогли собраться вместе хорошо провести напишите мне до пятницы кто сможет поехать стоимость проживания пребывания составляет евро человека возникнут какие нибудь какие-нибудь вопросы обязательно сообщите заранее отправьте наверное встретимся вечером результатах возможно успеем закончить работу сможем подготовить необходимые документы срок суммы сумма рублей правило правило число конечно конечный').split())
        def known(self,w):
            return w in self.valid
        def lemmas(self,w):
            return {'встреча'} if w in {'встречи','встрече','встреча'} else {'получиться'} if w in {'получиться','получится'} else {w} if self.known(w) else set()
        def safe_inflection(self,a,b):
            return bool(self.lemmas(a)&self.lemmas(b))
        def proper(self,w):
            return w=='москва'
        def cases(self,w):
            return {'gent','nomn'} if w=='встречи' else {'loct'} if w=='встрече' else set()
        def suggestions(self,w):
            return {'паедим':['поедем'],'превет':['привет'],'дамой':['домой'],'праживания':['проживания']}.get(w,[])
        def imperative(self,w):
            return w in {'напишите','сообщите','отправьте'}
        def finite(self,w):
            return w in {'возникнут','будет','сможем','сможет'}
    lex=FakeLex()
    merge=n['merge_line']
    rules=n['punctuation_rules']
    fix=n['apply_review_edits']
    def eq(a,b):
        nonlocal checks
        if a!=b:
            raise AssertionError((a,b))
        checks+=1
    pairs=[
      ('превет я севодня забыл пазванить тебе потомушто был сильно занят на роботе извени пожалуста','Привет, я сегодня забыл позвонить тебе, потому что был сильно занят на работе. Извини, пожалуйста.'),
      ('слушай я вчира разговаривал с друзями и мы ришили што на выходных паедим за город если канешно погода будет харошая','Слушай, я вчера разговаривал с друзьями, и мы решили, что на выходных поедем за город, если, конечно, погода будет хорошая.'),
      ('вчера я договаривался с колегами о встречи но они непредупредили меня что планы поменялись в итоге я зря потратил время и пришлось возвращатся дамой','Вчера я договаривался с коллегами о встрече, но они не предупредили меня, что планы поменялись. В итоге я зря потратил время и пришлось возвращаться домой.'),
      ('я незнаю получиться ли у всех приехать потомушто некоторые ещё не определились с планами.','Я не знаю, получится ли у всех приехать, потому что некоторые ещё не определились с планами.'),
      ('было бы здорово еслибы мы смогли собратся вместе и хорошо провести время.','Было бы здорово, если бы мы смогли собраться вместе и хорошо провести время.'),
      ('мы сможем подготовить все не обходимые дакументы','Мы сможем подготовить все необходимые документы.'),
      ('пожалуйсто напишите мне до пятници кто сможет поехать','Пожалуйста, напишите мне до пятницы, кто сможет поехать.'),
      ('стоимость праживания составляет 150 евро на человека','Стоимость проживания составляет 150 евро на человека.'),
      ('если возникнут какие нибудь вапросы обязательно сообщите мне зарание','Если возникнут какие-нибудь вопросы, обязательно сообщите мне заранее.')]
    for a,b in pairs:
        eq(merge(a,b,lex),(b,0))
    eq(merge('превет я забыл позвонить тебе','Привет, я забыл поздравить тебе.',lex),('Привет, я забыл позвонить тебе.',1))
    eq(merge('стоимость праживания составляет 150 евро','Стоимость пребывания составляет 150 евро.',lex),('Стоимость праживания составляет 150 евро.',1))
    eq(merge('превет я отправил документ','Привет, я отправил новый документ.',lex)[0],'Привет, я отправил документ.')
    eq(merge('я не оплатил деньги','Я оплатил деньги.',lex)[0],'Я не оплатил деньги.')
    eq(merge('я не оплатил деньги','Я неоплатил деньги.',lex)[0],'Я не оплатил деньги.')
    eq(merge('я отправил документ','Я отправил.',lex)[0],'Я отправил документ')
    eq(merge('я оплатил деньги','Я не оплатил деньги.',lex)[0],'Я оплатил деньги.')
    eq(merge('отправил 100 рублей','Отправил 1000 рублей.',lex)[0],'отправил 100 рублей')
    eq(merge('сумма 12 500 рублей','Сумма 12  500 рублей.',lex)[0],'сумма 12 500 рублей')
    eq(merge('https://example.com/a','https://example.com/b',lex)[0],'https://example.com/a')
    eq(merge('почта test@example.com','Почта test@example.net',lex)[0],'почта test@example.com')
    eq(merge('я забыл `print(5)`','Я забыл `print(6)`.',lex)[0],'я забыл `print(5)`')
    eq(merge('превет 😊','Привет.',lex)[0],'Привет 😊')
    eq(merge('превет  я','Привет, я.',lex)[0],'Привет  я.')
    eq(merge('превет!','Привет.',lex)[0],'Привет!')
    eq(n['distance']('првиет','привет'),1)
    eq(n['grammar_hints']('о встречи',lex),['о встречи: проверь падеж'])
    eq(n['grammar_hints']('о встрече',lex),[])
    eq(n['hints']('паедим',lex),{'паедим':['поедем']})
    eq(rules('Пожалуйста напишите мне.',lex),'Пожалуйста, напишите мне.')
    eq(rules('Пожалуйста, напишите мне.',lex),'Пожалуйста, напишите мне.')
    eq(rules('Если конечно погода будет хорошая.',lex),'Если, конечно, погода будет хорошая.')
    eq(rules('Если конечно не возникнут вопросы.',lex),'Если, конечно, не возникнут вопросы.')
    eq(rules('Если конечно число, то ...',lex),'Если конечно число, то ...')
    eq(rules('«Пожалуйста напишите»',lex),'«Пожалуйста напишите»')
    eq(rules('Пожалуйста.',lex),'Пожалуйста.')
    # The actual morphology method with test-double parses: -ться/-тся, not tense rewrite.
    from types import SimpleNamespace as NS
    real_lex=n['Lexicon'].__new__(n['Lexicon'])
    def parse(w):
        t=NS(POS='INFN' if w=='получиться' else 'VERB',tense='past' if w=='получилось' else 'futr',person='3per',number='sing',mood='indc',gender=None)
        return [NS(is_known=True,normal_form='получиться',tag=t)]
    real_lex.morph=NS(parse=parse)
    eq(real_lex.safe_inflection('получиться','получится'),True)
    eq(real_lex.safe_inflection('получится','получиться'),True)
    eq(real_lex.safe_inflection('получится','получилось'),False)
    # Exact layout preservation, including long unbroken protected spans and CRLF.
    samples=['  строка\r\n\r\n```python\r\nprint(123)\r\n```\r\n'+('я сегодня разговаривал. '*200),'  А. С. Пушкин. Текст.  Ещё текст.\r\n', 'https://example.org/'+('a'*1800)+' дальше', ('слово '*1500).strip(), '\n\t\n','сумма 12 500. Срок 15.12.2026. Ссылка https://example.com/a?x=3']
    for text in samples:
        eq(''.join(x for x,_ in n['sentence_document'](text)),text)
    eq(all(not active for line,active in n['sentence_document']('```python\nprint(123)\n```\n')),True)
    eq(len(list(n['sentence_document']('Первое предложение. Второе предложение.'))),2)
    eq(len(list(n['sentence_document']('А. С. Пушкин написал письмо.'))),1)
    a='мы поедим за город, если конечно погода будет хорошая'
    b='Мы поедем за город, если, конечно, погода будет хорошая.'
    ed=[{'before':'мы','after':'Мы'},{'before':'поедим','after':'поедем'},{'before':'если конечно','after':'если, конечно,'},{'before':'хорошая','after':'хорошая.'}]
    eq(fix(a,a,ed,lex),(b,4,0))
    eq(fix('кот кот','кот кот',[{'before':'кот','after':'Кот'}],lex),('кот кот',0,1))
    eq(fix('сумма 12 500','сумма 12 500',[{'before':'500','after':'900'}],lex),('сумма 12 500',0,1))
    eq(fix('я не оплатил деньги','я не оплатил деньги',[{'before':'не оплатил','after':'оплатил'}],lex),('я не оплатил деньги',0,1))
    eq(fix('я забыл позвонить','я забыл позвонить',[{'before':'позвонить','after':'поздравить'}],lex),('я забыл позвонить',0,1))
    eq(fix('пожалуйста напишите.\nпожалуйста напишите.','пожалуйста напишите.\nпожалуйста напишите.',[{'line':1,'before':'пожалуйста','after':'Пожалуйста,'},{'line':2,'before':'пожалуйста','after':'Пожалуйста,'}],lex),('Пожалуйста, напишите.\nПожалуйста, напишите.',2,0))
    eq(fix('кот кот','кот кот',[{'line':0,'before':'кот','after':'Кот'}],lex),('кот кот',0,1))
    eq(fix('сумма 12 500 рублей','сумма 12 500 рублей',[{'line':1,'before':'12 500 рублей','after':'12 500 рублей.'}],lex),('сумма 12 500 рублей.',1,0))
    eq(fix('сумма 12 500 рублей','сумма 12 500 рублей',[{'line':1,'before':'12 500 рублей','after':'12 900 рублей.'}],lex),('сумма 12 500 рублей',0,1))
    eq(n['_hyphen_word']('кто','нибудь',lex),True)
    eq(n['_hyphen_word']('кот','документ',lex),False)
    class Response:
        def __init__(self,obj):
            self.raw=json.dumps(obj,ensure_ascii=False).encode()
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return False
        def read(self,n):
            return self.raw[:n]
    class Opener:
        def __init__(self,transform,review=None):
            self.transform=transform
            self.review=review
            self.calls=0
        def open(self,req,timeout):
            assert req.full_url.startswith('http://127.0.0.1:11434/')
            if req.full_url.endswith('/api/tags'):
                return Response({'models':[{'name':'qwen3:8b'}]})
            data=json.loads(req.data)
            assert data['think'] is False and data['options']['num_ctx']==4096
            body=json.loads(data['messages'][1]['content'])
            self.calls+=1
            if 'draft' in body:
                content={'edits':self.review(body) if self.review else []}
            else:
                content={'corrected':self.transform(body['text'],bool(body.get('review')))}
            return Response({'done':True,'done_reason':'stop','message':{'content':json.dumps(content,ensure_ascii=False)}})
    def run(text,op,report=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return n['local_correct'](text,op,lex,report)
    op=Opener(lambda s,retry:s.replace('превет','Привет').replace('паедим','поедем'))
    eq(run('  превет\r\nмы паедим\r\n',op),'  Привет\r\nмы поедем\r\n')
    eq(op.calls,2)
    # Simulate the reported failure: a synonym in one sentence, normal corrections elsewhere.
    a='превет я забыл позвонить тебе. стоимость праживания составляет 150 евро.\n\nпожалуйста напишите мне.'
    def transform(s,retry):
        return s.replace('превет','Привет,').replace('позвонить','позвонить' if retry else 'поздравить').replace('стоимость','Стоимость').replace('праживания','проживания' if retry else 'пребывания').replace('пожалуйста','Пожалуйста')
    report={}
    op=Opener(transform)
    eq(run(a,op,report),'Привет, я забыл позвонить тебе. Стоимость проживания составляет 150 евро.\n\nПожалуйста, напишите мне.')
    eq(report['failed'],0)
    eq(op.calls,6)
    # Repeated synonym and failed review: no silent loss, partial status exposed.
    report={}; op=Opener(lambda s,retry:s.replace('праживания','пребывания').replace('стоимость','Стоимость'))
    eq(run('стоимость праживания составляет 150 евро.',op,report),'Стоимость праживания составляет 150 евро.')
    eq(report['partial'],True)
    # A model merging separate sentences must be retried on their own, never pasted wholesale.
    op=Opener(lambda s,retry:s.replace('\n',' ').replace('превет','Привет'))
    eq(run('превет. превет.',op),'Привет. Привет.')
    op=Opener(lambda s,retry:s.replace('превет','Привет'))
    long=('превет я сегодня разговаривал. '*280).strip()
    eq(run(long,op),long.replace('превет','Привет'))
    eq(op.calls>2,True)
    op=Opener(lambda s,retry:s,lambda body:ed if body['draft']=='мы поедим за город, если конечно погода будет хорошая' else [])
    eq(run('мы поедим за город, если конечно погода будет хорошая',op),b)
    class Broken(Opener):
        def open(self,req,timeout):
            if req.full_url.endswith('/api/tags'):
                return super().open(req,timeout)
            return Response({'done':True,'done_reason':'length','message':{'content':''}})
    try:
        run('превет',Broken(lambda s,r:s))
    except RuntimeError:
        checks+=1
    else:
        raise AssertionError('truncated model response accepted')
    # Seeded adversarial insertion/deletion checks. Source tokens must not disappear.
    rng=random.Random(741); words=['кот','документ','письмо','деньги','город','погода','работу','друг']
    for i in range(24):
        source=' '.join(rng.sample(words,len(words)))
        tokens=source.split()
        idx=rng.randrange(len(tokens))
        proposal=tokens[:idx]+tokens[idx+1:]
        result,_=merge(source,' '.join(proposal),lex)
        eq(n['_WORD'].findall(result),tokens)
        proposal=tokens[:idx]+['новый']+tokens[idx:]
        result,_=merge(source,' '.join(proposal),lex)
        eq(n['_WORD'].findall(result),tokens)
    return checks



class CorrectorRegression(unittest.TestCase):
    def test_v14_contract(self):
        self.assertEqual(run_regression(), 118)


if __name__ == "__main__":
    unittest.main()
