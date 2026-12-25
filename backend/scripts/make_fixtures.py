"""Generate original, clearly synthetic offline color-search fixtures."""
import argparse
from pathlib import Path
import subprocess

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="examples")
    out=Path(parser.parse_args().output)
    out.mkdir(parents=True,exist_ok=True)
    for name,(a,b) in {"entrance":("red","blue"),"reception":("green","yellow"),"corridor":("black","white")}.items():
        path=out/(name+".mp4")
        subprocess.run(["ffmpeg","-v","error","-n","-f","lavfi","-i",f"color=c={a}:s=320x180:r=10:d=3","-f","lavfi","-i",f"color=c={b}:s=320x180:r=10:d=3","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",str(path)],check=True)
        print(path, f"{a} 0–3s; {b} 3–6s")
if __name__=="__main__":main()
