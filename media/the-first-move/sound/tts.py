import json,os,sys,urllib.request,base64
def tts(voice,text,out,model='eleven_v3',seed=7,stab=.5,sim=.75,style=0,speed=1.0,prev=None,nxt=None):
    b={'text':text,'model_id':model,'seed':seed,'voice_settings':{'stability':stab,'similarity_boost':sim,'style':style,'use_speaker_boost':True,'speed':speed}}
    if prev:b['previous_text']=prev
    if nxt:b['next_text']=nxt
    r=urllib.request.Request(f'https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128',json.dumps(b).encode(),{'xi-api-key':os.environ['ELEVENLABS_API_KEY'],'Content-Type':'application/json'})
    try:d=json.load(urllib.request.urlopen(r,timeout=120))
    except urllib.error.HTTPError as e:print(voice,model,e.code,e.read().decode()[:400]);return None
    open(out,'wb').write(base64.b64decode(d['audio_base64']));a=d.get('alignment') or {};json.dump(a,open(out[:-4]+'.json','w'));return a
