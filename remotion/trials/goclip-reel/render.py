import json, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
T=json.loads(Path("times.json").read_text()); FPS=30; N=round(T["seconds"]*FPS); K=4
def key(w): return "".join(c for c in w.lower() if c.isalnum())
def starts():
    # each headline starts on its first spoken word
    lines=["you record","and your best","stay buried","getting them","hours of","goclip does","goclip finds","and cuts","shorts reels","prices lists","show up","your own","change the","then download","goclip opens","leave your","and get"]
    w=[key(x["w"]) for x in T["words"]]; i=0; out=[]
    for l in lines:
        l=l.split(); i=next(j for j in range(i,len(w)) if w[j:j+len(l)]==l); out.append(round(max(0,T["words"][i]["start"]-.05),3)); i+=1
    return out
W=starts(); P=T["parts"]; S=[0,P[1],P[3],P[4],P[5],P[6],P[8],T["seconds"]+1]
if __name__=="__main__": print(W,S,N)
def part(k):
    d=Path(f"r{k}.mp4"); a,b=N*k//K,N*(k+1)//K
    ff=subprocess.Popen(["ffmpeg","-v","error","-y","-f","image2pipe","-framerate",str(FPS),"-c:v","mjpeg","-i","-","-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p","-c:v","libx264","-preset","slow","-crf","16","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",str(d)],stdin=subprocess.PIPE)
    with sync_playwright() as p:
        g=p.chromium.launch().new_page(viewport=dict(width=1080,height=1920)); g.on("pageerror",lambda e:print("ERR",e)); g.add_init_script("window.TIMES="+json.dumps(dict(w=W,s=S))); g.goto("file:///home/claude/reel/reel.html"); g.wait_for_timeout(500)
        for i in range(a,b): g.evaluate("t=>seek(t)",i/FPS); ff.stdin.write(g.screenshot(type="jpeg",quality=96))
    ff.stdin.close(); assert ff.wait()==0; return d
if __name__=="__main__":
    with ProcessPoolExecutor(K) as x: ds=list(x.map(part,range(K)))
    Path("l.txt").write_text("".join(f"file '{d}'\n" for d in ds))
    subprocess.run("ffmpeg -v error -y -f concat -safe 0 -i l.txt -i sound.m4a -map 0:v -map 1:a -c copy -movflags +faststart GoClip-Reel.mp4",shell=True,check=True)
