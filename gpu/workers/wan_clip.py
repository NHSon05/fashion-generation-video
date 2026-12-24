# Wan2.2 I2V A14B GGUF Q4_K_M worker, from notebooks/Fashion-TryOn-Colab-A100.ipynb cell 4.
# gpu.fashion.worker prepends W, H, F, STEPS, SEED, PROMPT, NEG, START, OUT, CACHE and runs it in the Wan model folder.
import os,time,gc,sys,torch,gguf,numpy as np,json
from pathlib import Path
from PIL import Image
from accelerate import init_empty_weights
from transformers import UMT5EncoderModel,UMT5Config,T5TokenizerFast
from safetensors import safe_open
from diffusers import AutoencoderKLWan,WanImageToVideoPipeline,WanTransformer3DModel,UniPCMultistepScheduler
from diffusers.loaders.single_file_utils import convert_wan_transformer_to_diffusers
from diffusers.quantizers.gguf.utils import GGUFParameter,dequantize_gguf_tensor
import subprocess
torch.set_grad_enabled(False)
# Pad the approved look to the video size, as the notebook did before starting the worker.
from PIL import ImageOps
_src=Image.open(START).convert('RGB')
ImageOps.pad(_src,(W,H),method=Image.Resampling.LANCZOS,color=_src.getpixel((0,0))).save(OUT+'.input.png')
START=OUT+'.input.png'
D=Path.cwd()
os.chdir(D)
start=time.time()
fp=torch.bfloat16
paired=torch.cuda.mem_get_info()[0] > 60*2**30
say_mode='CFG ghép' if paired else 'CFG tuần tự'
print('A100 · BF16 ·',say_mode,flush=True)
def clean():
    gc.collect()
    torch.cuda.empty_cache()
def say(*s):
    print(round(time.time()-start),'s |',*s,'| peak VRAM',round(torch.cuda.max_memory_allocated()/2**30,2),'GiB',flush=True)
def embed():
    tok=T5TokenizerFast.from_pretrained('tokenizer',local_files_only=True)
    inputs=tok([PROMPT,NEG],padding=True,truncation=True,max_length=512,return_tensors='pt').to('cuda')
    with init_empty_weights():
        enc=UMT5EncoderModel(UMT5Config.from_pretrained('text_encoder',local_files_only=True)).eval()
    names=json.loads(Path('text_encoder/model.safetensors.index.json').read_text())['weight_map']
    def load(k):
        with safe_open('text_encoder/'+names[k],framework='pt',device='cpu') as f:
            return torch.nn.Parameter(f.get_tensor(k).to(device="cuda",dtype=fp),requires_grad=False)
    for nm in ['shared.weight','encoder.embed_tokens.weight']:
        if nm in names: break
    enc.shared.weight=enc.encoder.embed_tokens.weight=load(nm)
    enc.encoder.final_layer_norm.weight=load('encoder.final_layer_norm.weight')
    def before(i):
        def pre(m,inp):
            for k,_ in list(m.named_parameters()):
                sub,n=k.rsplit('.',1)
                setattr(m.get_submodule(sub),n,load(f'encoder.block.{i}.'+k))
        return pre
    def drop(m,inp,out):
        m.to_empty(device='meta')
    for i,m in enumerate(enc.encoder.block):
        m.register_forward_pre_hook(before(i))
        m.register_forward_hook(drop)
    feats=enc(**inputs).last_hidden_state
    feats=feats*inputs.attention_mask.unsqueeze(-1)
    assert torch.isfinite(feats).all()
    return torch.nn.functional.pad(feats,(0,0,0,512-feats.size(1))).float()
def vae():
    v=AutoencoderKLWan.from_pretrained('vae',local_files_only=True,torch_dtype=torch.float32).eval().cuda()
    if hasattr(v,'enable_tiling'): v.enable_tiling()
    return v
def prepare():
    v=vae()
    pipe=WanImageToVideoPipeline(tokenizer=None,text_encoder=None,vae=v,scheduler=None,boundary_ratio=.9)
    image=Image.open(START).convert('RGB')
    im=pipe.video_processor.preprocess(image,height=H,width=W).cuda()
    return pipe.prepare_latents(im,1,16,H,W,F,torch.float32,torch.device('cuda'),torch.Generator(device='cuda').manual_seed(SEED))
def expert(label):
    with init_empty_weights():
        net=WanTransformer3DModel.from_config(WanTransformer3DModel.load_config('transformer',local_files_only=True))
    for n,b in list(net.named_buffers()):
        attr,key=n.rsplit('.',1)
        setattr(net.get_submodule(attr),key,b.cuda())
    reader=gguf.GGUFReader(str(next(Path(label).glob('*.gguf'))))
    src=convert_wan_transformer_to_diffusers({t.name:t for t in reader.tensors})
    for name,p in list(net.named_parameters()):
        if name not in src:raise KeyError((name,list(src)[:4]))
        t=src.pop(name)
        raw=torch.from_numpy(np.array(t.data,copy=True)).cuda()
        shape=tuple(p.shape)
        kind=t.tensor_type.name
        parent,_,attr=name.rpartition('.')
        obj=net.get_submodule(parent)
        if kind in ('F32','F16','BF16'):
            if kind=='BF16':raw=raw.view(torch.bfloat16)
            setattr(obj,attr,torch.nn.Parameter(raw.reshape(shape).to(fp),requires_grad=False))
        else:
            q=GGUFParameter(raw,quant_type=t.tensor_type)
            value=dequantize_gguf_tensor(q).reshape(shape).to(fp)
            setattr(obj,attr,torch.nn.Parameter(value,requires_grad=False))
            del q,value
        del raw
    assert not any(p.is_meta for p in net.parameters())
    say(label,'loaded, extra keys',list(src)[:3])
    return net.eval()
def run():
    say('Wan2.2 I2V A14B · GGUF Q4_K_M',W,H,F,STEPS)
    key='a100-'+__import__('hashlib').sha256(json.dumps([PROMPT,NEG]).encode()).hexdigest()[:16]+'.npy'
    if not Path(key).exists():
        np.save(key+'.partial.npy',embed().cpu().numpy())
        Path(key+'.partial.npy').replace(key)
    ctx=torch.from_numpy(np.load(key,allow_pickle=False)).to(device="cuda",dtype=fp)
    clean()
    say('UMT5 ready')
    lat,cond=prepare()
    clean()
    say('VAE ready',cond.shape)
    sch=UniPCMultistepScheduler.from_pretrained('scheduler',local_files_only=True,flow_shift=5.0)
    sch.set_timesteps(STEPS,device='cuda')
    model=None
    stage=None
    cache=Path(CACHE)
    cache.mkdir(exist_ok=True)
    for i,t in enumerate(sch.timesteps):
        dest=cache/f'step-{i+1:03d}.npy'
        if dest.exists():
            prev=torch.from_numpy(np.load(dest,allow_pickle=False)).cuda()
            assert prev.shape==lat.shape and torch.isfinite(prev).all()
            lat=sch.step(prev,t,lat,return_dict=False)[0]
            say('Phục hồi',i+1,'/',STEPS)
            continue
        label='HighNoise' if t.item()>=900 else 'LowNoise'
        if label!=stage:
            del model
            clean()
            model=expert(label)
            stage=label
        x=torch.cat((lat,cond),1).to(fp)
        if paired:
            y=model(hidden_states=x.repeat(2,1,1,1,1),timestep=t.expand(2),encoder_hidden_states=ctx,return_dict=False)[0]
            pos,neg=y.float().chunk(2)
            del y
        else:
            pos,neg=[model(hidden_states=x,timestep=t.expand(1),encoder_hidden_states=e,return_dict=False)[0].float() for e in ctx.chunk(2)]
        guided=neg+3.5*(pos-neg)
        lat=sch.step(guided,t,lat,return_dict=False)[0]
        assert torch.isfinite(lat).all(), 'non-finite at step '+str(i)
        tmp=cache/'next.npy'
        np.save(tmp,guided.cpu().numpy())
        tmp.replace(dest)
        say(label,i+1,'/',STEPS,'std',round(lat.std().item(),4))
    del model
    clean()

    return lat
def decode(lat):
    v=vae()
    def stat(x):return torch.tensor(x,device='cuda').view(1,16,1,1,1)
    x=v.decode(lat*stat(v.config.latents_std)+stat(v.config.latents_mean),return_dict=False)[0]
    assert torch.isfinite(x).all() and x.std()>.02
    frames=(x[0].permute(1,2,3,0).float()/2+.5).clamp(0,1).cpu().numpy()
    assert frames.shape==(F,H,W,3)
    subprocess.run(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','16','-i','pipe:0','-an','-c:v','libx264','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',OUT],input=np.rint(frames*255).astype(np.uint8).tobytes(),check=True)
    say('VIDEO DONE',len(frames),'frames | mean change',round(float(np.abs(frames[1:]-frames[:-1]).mean()),5))
decode(run())

