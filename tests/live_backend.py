import json, urllib.request, urllib.error, re
BASE='http://127.0.0.1:8000'
def stream(text, history):
    request=urllib.request.Request(BASE+'/predict/stream', data=json.dumps({'text':text,'history':history}).encode(), headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=120) as response:
        events=[json.loads(line[6:]) for line in response.read().decode().splitlines() if line.startswith('data: ')]
    metadata=next((e for e in events if e.get('type')=='metadata'),{})
    content=''.join(e.get('content','') for e in events if e.get('type')=='content')
    assert events[-1]['type']=='done', events[-1]
    return metadata, content
first,answer=stream('What is ibuprofen?',[])
assert first['status']=='success',first
assert len(first.get('citations',[]))>0
assert re.search(r'\[\d+\]',answer), 'No inline citations'
assert set(re.findall(r'\[(\d+)\]',answer)) <= {c['id'] for c in first['citations']}
history=[{'role':'user','content':'What is ibuprofen?'},{'role':'assistant','content':answer}]
second,followup=stream('And side effects?',history)
assert 'ibuprofen' in second.get('rewritten_query','').lower(),second
ambiguous,_=stream('Is it safe?', [{'role':'user','content':'Compare ibuprofen and metformin.'},{'role':'assistant','content':'Ibuprofen and metformin are different medications.'}])
assert ambiguous['status']=='clarification', ambiguous
new_topic,_=stream('What is asthma?',history)
assert 'ibuprofen' not in (new_topic.get('rewritten_query') or '').lower()
for body,content_type,expected in [(b'hello','text/plain',415),(b'','audio/wav',400)]:
    try:
        urllib.request.urlopen(urllib.request.Request(BASE+'/transcribe',data=body,headers={'Content-Type':content_type}))
        raise AssertionError('Expected audio validation error')
    except urllib.error.HTTPError as e: assert e.code==expected,e.code
print(json.dumps({'initial':first['status'],'citation_count':len(first['citations']),'inline_citations':re.findall(r'\[\d+\]',answer),'followup':second.get('rewritten_query'),'ambiguous':ambiguous['status'],'new_topic':new_topic.get('rewritten_query') or 'unchanged','audio_validation':'passed'}))
