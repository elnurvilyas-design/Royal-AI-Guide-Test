import os, hmac, json
from urllib.request import Request, urlopen
from urllib.parse import quote
from flask import Flask, request, jsonify, Response
from openai import OpenAI
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=65536
origin=os.environ['ALLOWED_ORIGIN']
token=os.environ['GUIDE_ACCESS_TOKEN']
assert len(token)>=32
client=OpenAI(timeout=35,max_retries=0)
@app.after_request
def cors(r):
    if request.headers.get('Origin')==origin:
        r.headers['Access-Control-Allow-Origin']=origin
        r.headers['Access-Control-Allow-Headers']='Authorization, Content-Type'
        r.headers['Access-Control-Allow-Methods']='POST, OPTIONS'
    return r
@app.route('/chat',methods=['POST','OPTIONS'])
def chat():
    if request.headers.get('Origin')!=origin:return jsonify(error='origin'),403
    if request.method=='OPTIONS':return '',204
    if not hmac.compare_digest(request.headers.get('Authorization',''),'Bearer '+token):return jsonify(error='auth'),401
    data=request.get_json(silent=True) or {}
    messages=data.get('messages',[])
    if not isinstance(messages,list) or not 1<=len(messages)<=20:return jsonify(error='messages'),400
    if any(not isinstance(m,dict) or m.get('role') not in ('user','assistant') or not isinstance(m.get('content'),str) or len(m['content'])>4000 for m in messages):return jsonify(error='invalid'),400
    try:
        r=client.chat.completions.create(model=os.getenv('OPENAI_MODEL','gpt-4.1-mini'),messages=[{'role':'system','content':'Ты Royal AI Guide, виртуальный помощник отельного гида. Отвечай на языке вопроса. Не выдумывай расписание, цены, статус рейсов или бронирования. Живые данные не подключены. Не запрашивай персональные данные. Сложные обращения передавай человеку.'}]+[{'role':m['role'],'content':m['content']} for m in messages],max_completion_tokens=700)
        return jsonify(reply=r.choices[0].message.content)
    except Exception as e:
        print('AI ERROR:', type(e).__name__, getattr(e, 'status_code', None), getattr(e, 'code', None), flush=True)
        return jsonify(error='provider unavailable'),502
@app.route('/tts',methods=['POST','OPTIONS'])
def tts():
    if request.headers.get('Origin')!=origin:return jsonify(error='origin'),403
    if request.method=='OPTIONS':return '',204
    if not hmac.compare_digest(request.headers.get('Authorization',''),'Bearer '+token):return jsonify(error='auth'),401
    data=request.get_json(silent=True)
    text=data.get('text') if isinstance(data,dict) else None
    if not isinstance(text,str) or not text.strip() or len(text)>4000:return jsonify(error='invalid text'),400
    key=os.getenv('ELEVENLABS_API_KEY')
    voice=os.getenv('ELEVENLABS_VOICE_ID')
    if not key or not voice:return jsonify(error='voice not configured'),503
    try:
        req=Request('https://api.elevenlabs.io/v1/text-to-speech/'+quote(voice,safe='')+'?output_format=mp3_44100_128',data=json.dumps({'text':text,'model_id':'eleven_flash_v2_5','voice_settings':{'stability':0.5,'similarity_boost':0.75}}).encode('utf-8'),headers={'xi-api-key':key,'Content-Type':'application/json','Accept':'audio/mpeg'},method='POST')
        with urlopen(req,timeout=25) as response:
            audio=response.read()
        return Response(audio,mimetype='audio/mpeg',headers={'Cache-Control':'no-store'})
    except Exception as e:
        print('TTS ERROR:',type(e).__name__,getattr(e,'code',None),flush=True)
        return jsonify(error='voice provider unavailable'),502
