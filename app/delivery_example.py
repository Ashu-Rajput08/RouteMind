"""Generate a local synthetic request, or send it to the running API."""
import argparse
import json
from urllib.request import Request,urlopen
from synthetic import make_case


def example(n=50):
    fleet,capacity,d,customers=make_case(split="dev",seed=18001,n=n,layout="mixed")
    return dict(fleet=fleet,capacity=capacity,depot=dict(x=d[1],y=d[2],ready=d[4],due=d[5]),
                customers=[dict(zip(("id","x","y","demand","ready","due","service"),row))
                           for row in customers])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--send",action="store_true")
    args=parser.parse_args()
    payload=json.dumps(example())
    if args.send:
        from route_ops import local_key
        request=Request("http://127.0.0.1:8765/v1/optimize",data=payload.encode(),
                        headers={"Content-Type":"application/json","Authorization":"Bearer "+local_key()})
        from urllib.request import build_opener,ProxyHandler
        with build_opener(ProxyHandler({})).open(request,timeout=30) as response:
            result=json.load(response)
        print(json.dumps({k:v for k,v in result.items() if k!="routes"},indent=2))
        print("First van",result["routes"][0]["stops"])
    else:
        print(payload)
