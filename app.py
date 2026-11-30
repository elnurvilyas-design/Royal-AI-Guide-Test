import os, hmac
from flask import Flask, request, jsonify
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
    except Exception:return jsonify(error='provider unavailable'),502
