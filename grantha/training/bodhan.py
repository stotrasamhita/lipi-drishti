#!/usr/bin/env python3
"""Train and score Bodhan's IndicBlockOCR on Grantha lines (Devanagari out).
  python bodhan.py score --model REPO/weights/ocr --repo REPO [--limit N]
  python bodhan.py train --repo REPO --out bodhan-run [--steps N]
Run from the training folder. Labels are what is printed, misprints included. The best round on val.jsonl is
kept in OUT/best; test sets are only read by `score`."""
import argparse,json,math,random,re,sys,time,unicodedata
from pathlib import Path
import torch
from PIL import Image
P=argparse.ArgumentParser();P.add_argument('what',choices=['train','score']);P.add_argument('--repo',required=True);P.add_argument('--model')
P.add_argument('--out',default='bodhan-run');P.add_argument('--steps',type=int,default=6000);P.add_argument('--batch',type=int,default=16)
P.add_argument('--lr',type=float,default=5e-5);P.add_argument('--every',type=int,default=250);P.add_argument('--patience',type=int,default=8)
P.add_argument('--sets',default='test,bala-test');P.add_argument('--limit',type=int);P.add_argument('--seed',type=int,default=3);P.add_argument('--only',help='train only the weights whose name matches (for a trial on a small machine)')
a=P.parse_args();a.model=a.model or f'{a.repo}/weights/ocr';sys.path.insert(0,a.repo)
from idp_contract import TEXT_PROMPT
from idp_crops import area_clamp
from idp_types import CropConfig
from transformers import AutoModelForImageTextToText,AutoProcessor,PreTrainedTokenizerFast
dev='cuda' if torch.cuda.is_available() else 'cpu';cfg=CropConfig()
proc=AutoProcessor.from_pretrained(a.model)
# transformers 5.27 puts Qwen's tokenizer rules on Bodhan's vocabulary, which breaks Indic letters into lost bytes.
# So the tokenizer is read from Bodhan's own file.
C=json.load(open(f'{a.repo}/weights/ocr/tokenizer_config.json',encoding='utf8'))
tok=PreTrainedTokenizerFast(tokenizer_file=f'{a.repo}/weights/ocr/tokenizer.json',eos_token=C['eos_token'],pad_token=C['pad_token'],unk_token=C['unk_token'],clean_up_tokenization_spaces=False)
tok.chat_template=proc.chat_template or proc.tokenizer.chat_template;proc.tokenizer=tok
PROMPT=proc.apply_chat_template([{'role':'user','content':[{'type':'image'},{'type':'text','text':TEXT_PROMPT}]}],add_generation_prompt=True,tokenize=False)
rows=lambda n:[json.loads(l) for l in open(f'{n}.jsonl',encoding='utf8')]
def img(r,rnd=None):
    im=Image.open(r['image']).convert('L')
    if rnd:  # small changes of size and slant, so that it does not learn one scan's habits
        im=im.resize((max(8,int(im.width*rnd.uniform(.85,1.15))),max(8,int(im.height*rnd.uniform(.9,1.1)))),Image.BICUBIC)
        im=im.rotate(rnd.uniform(-.6,.6),expand=True,fillcolor=255,resample=Image.BICUBIC)
    c=Image.new('L',(im.width+24,im.height+24),255);c.paste(im,(12,12));return area_clamp(c.convert('RGB'),cfg)
nf=lambda s:' '.join(unicodedata.normalize('NFC',s.replace('\u2581',' ')).split())
def dist(x,y):
    p=list(range(len(y)+1))
    for i,c in enumerate(x,1):
        q=[i]
        for j,d in enumerate(y,1):q.append(min(p[j]+1,q[-1]+1,p[j-1]+(c!=d)))
        p=q
    return p[-1]
@torch.inference_mode()
def read(m,R,bs=16):
    m.eval();out=[];tok.padding_side='left'
    for i in range(0,len(R),bs):
        c=R[i:i+bs];x=proc(text=[PROMPT]*len(c),images=[img(r) for r in c],padding=True,return_tensors='pt').to(dev)
        with torch.autocast(dev,dtype=torch.bfloat16):
            # the checkpoint's own end token is wrong unless taken from the tokenizer (see idp_recognizer.py)
            o=m.generate(**x,max_new_tokens=200,do_sample=False,use_cache=True,eos_token_id=tok.eos_token_id,pad_token_id=tok.pad_token_id)
        out+=[nf(t) for t in tok.batch_decode(o[:,x['input_ids'].shape[1]:],skip_special_tokens=True)]
    return out
def acc(R,H):
    # shape alone, and with spaces: spacing in the labels is less certain than letters
    f=lambda g:100*(1-sum(dist(g(h),g(nf(r['text']))) for r,h in zip(R,H))/max(1,sum(len(g(nf(r['text']))) for r in R)))
    return f(lambda s:s),f(lambda s:s.replace(' ',''))
def load(dt):return AutoModelForImageTextToText.from_pretrained(a.model,dtype=dt,attn_implementation='sdpa').to(dev)
if a.what=='score':
    m=load(torch.bfloat16)
    for s in a.sets.split(','):
        R=rows(s);G={'g':[r for r in R if '/g' in r['image']],'v':[r for r in R if '/v' in r['image']]} if s=='test' else {s:R}
        for k,Q in G.items():
            Q=Q[:a.limit];t=time.time();H=read(m,Q);x,y=acc(Q,H);print(f'{s} {k}: {len(Q)} lines, {x:.2f}% characters right, {y:.2f}% without spaces, {time.time()-t:.0f} s',flush=True)
            Path(f'bodhan-{Path(a.model).name}-{k}.tsv').write_text(''.join(f"{r['image']}\t{nf(r['text'])}\t{h}\n" for r,h in zip(Q,H)),encoding='utf8')
            for r,h in list(zip(Q,H))[:3]:print('   print:',nf(r['text']),'\n   read: ',h)
    sys.exit()
for k in ('real','bala','joined','synth','val'):
    for r_ in rows(k):
        t_=nf(r_['text'])
        if tok.decode(tok(t_,add_special_tokens=False)['input_ids']).strip()!=t_:sys.exit(f'the tokenizer spoils this answer: {t_}')
rnd=random.Random(a.seed);torch.manual_seed(a.seed)
# how often each set is drawn: real print is scarce, so it is shown more often than its size
S={'real':.35,'bala':.10,'joined':.30,'synth':.25};D={k:rows(k) for k in S};V=rows('val')[:a.limit]
def batch():
    R=[rnd.choice(D[k]) for k in rnd.choices(list(S),list(S.values()),k=a.batch)];tok.padding_side='right'
    x=proc(text=[PROMPT+nf(r['text'])+tok.eos_token for r in R],images=[img(r,rnd) for r in R],padding=True,return_tensors='pt')
    y=x['input_ids'].clone();y[x['attention_mask']==0]=-100
    for i,r in enumerate(R):  # learn only the answer, not the prompt or the picture
        n=len(tok(nf(r['text'])+tok.eos_token,add_special_tokens=False)['input_ids']);e=int(x['attention_mask'][i].sum());y[i,:e-n]=-100
    x['labels']=y;return x.to(dev)
m=load(torch.float32);m.config.use_cache=False;m.gradient_checkpointing_enable()
if a.only:
    for n,p in m.named_parameters():p.requires_grad=bool(re.search(a.only,n))
    m.enable_input_require_grads()
W=[p for p in m.parameters() if p.requires_grad];print('weights trained:',sum(p.numel() for p in W)//10**6,'M');opt=torch.optim.AdamW(W,lr=a.lr,weight_decay=.01)
warm=min(200,a.steps//10+1);sch=torch.optim.lr_scheduler.LambdaLR(opt,lambda s:min((s+1)/warm,.5*(1+math.cos(math.pi*min(1,s/a.steps)))+.02))
b=batch();q=b['labels'][0];print('first answer:',tok.decode(q[q!=-100]));print('image tokens per line:',int((b['input_ids']==m.config.image_token_id).sum())//a.batch,flush=True)
O=Path(a.out);O.mkdir(exist_ok=True);best=-1e9;bad=0;t=time.time();tot=0
for s in range(1,a.steps+1):
    m.train()
    with torch.autocast(dev,dtype=torch.bfloat16):l=m(**b).loss
    l.backward();torch.nn.utils.clip_grad_norm_(W,1.);opt.step();sch.step();opt.zero_grad(set_to_none=True);tot+=float(l.detach());b=batch()
    if s%a.every==0 or s==a.steps:
        x,y=acc(V,read(m,V));print(f'step {s} loss {tot/((s-1)%a.every+1):.3f} val {x:.2f}% ({y:.2f}% without spaces) {time.time()-t:.0f} s',flush=True);tot=0
        if y>best:best=y;bad=0;m.save_pretrained(O/'best');proc.save_pretrained(O/'best')
        else:bad+=1
        if bad>=a.patience:print('no longer improving');break
print(f'best val {best:.2f}% without spaces, in {O}/best')
