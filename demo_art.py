"""Procedural artwork and articulated animation, measured in 1280 × 720 film pixels."""

import math
import random
from functools import lru_cache

import cv2 as cv
import numpy as np

W,H,FPS=1280,720,24
TAU=math.tau


def ease(x:float) -> float:
    x=max(0.,min(x,1.))
    return x*x*(3-2*x)


@lru_cache(maxsize=256)
def rgb(code:str) -> tuple:
    return tuple(bytes.fromhex(code))


def bezier(a,b,c,d):
    for i in range(1,13):
        t=i/12
        y=1-t
        yield tuple(y**3*a[j]+3*y*y*t*b[j]+3*y*t*t*c[j]+t**3*d[j] for j in (0,1))


class Art:
    def __init__(self,img=None,x=0,y=0,angle=0):
        self.a=np.zeros((H,W,4),np.uint8) if img is None else img
        self.x=x
        self.y=y
        self.c=math.cos(angle)
        self.s=math.sin(angle)
        self.angle=angle

    def pt(self,x,y):
        return round(self.x+x*self.c-y*self.s),round(self.y+x*self.s+y*self.c)

    def at(self,x,y,angle=0):
        return Art(self.a,*self.pt(x,y),self.angle+angle)

    def p(self,color,*points,stroke=0):
        pts=[points[0]]
        for a in points[1:]:
            if len(a)==6:
                pts.extend(bezier(pts[-1],a[:2],a[2:4],a[4:]))
            else:
                pts.append(a)
        shape=np.int32([self.pt(*z) for z in pts])
        fill=(*rgb(color),255)
        if stroke:
            cv.polylines(self.a,[shape],False,fill,stroke,cv.LINE_AA)
        else:
            cv.fillPoly(self.a,[shape],fill,cv.LINE_AA)

    def e(self,color,x,y,rx,ry=None,angle=0,stroke=-1):
        cv.ellipse(self.a,self.pt(x,y),(int(rx),int(ry or rx)),math.degrees(self.angle)+angle,0,360,(*rgb(color),255),stroke,cv.LINE_AA)

    def rect(self,col,x,y,w,h):
        self.p(col,(x,y),(x+w,y),(x+w,y+h),(x,y+h))


def gradient(top,bottom):
    return np.repeat(np.linspace(rgb(top),rgb(bottom),H,dtype=np.uint8)[:,None,:],W,1)


def halo(img,x,y,r,tint):
    x,y=round(x),round(y)
    x0=max(x-r,0)
    x1=min(x+r,W)
    y0=max(y-r,0)
    y1=min(y+r,H)
    Y,X=np.ogrid[y0-y:y1-y,x0-x:x1-x]
    field=np.maximum(0,1-(Y*Y+X*X).astype(np.float32)/(r*r))**3
    part=img[y0:y1,x0:x1,:3]
    cv.add(part,(field[:,:,None]*np.float32(tint)).astype(np.uint8),dst=part)


def pine(d,x,y,size,color):
    for j in range(5):
        h=y-size+j*.16*size
        w=size*(.1+.04*j)
        d.p(color,(x,h),(x+w*.48,h+.19*size),(x+w,h+.28*size),(x+w*.08,h+.24*size),(x-w,h+.29*size),(x-w*.44,h+.17*size))


@lru_cache
def room():
    a=gradient("274249","102432")
    d=Art(a)
    for x in range(10,1280,86):
        d.rect("263e44",x,0,2,720)
    for x,y,w,h in [(338,73,230,296),(630,153,146,153),(635,341,122,138)]:
        d.rect("13252e",x-8,y+18,w+6,h)
        d.rect("a3744b",x,y,w,h)
        d.rect("563f34",x+5,y+5,w-10,h-10)
        d.rect("cda67b",x+12,y+12,w-24,h-24)
        d.rect("526061",x+22,y+22,w-44,h-44)
        d.e("df9960",x+.5*w,y+.44*h,w*.17)
        d.p("314757",(x+22,y+.56*h),(x+w*.4,y+.42*h),(x+w*.66,y+.63*h),(x+w-22,y+.47*h),(x+w-22,y+h-22),(x+22,y+h-22))
    # Bookcase and reading lamp
    rng=random.Random(37)
    d.rect("161e29",0,0,289,720)
    for i in range(4):
        x=-5
        level=104+i*148
        while x<245:
            w=rng.randint(15,35)
            h=rng.randint(67,134)
            d.rect(rng.choice(["4c3331","643632","265253","85624a","27383e","514742"]),x,level-h,w,h)
            d.rect("865d3e",x+2,level-22,w-4,2)
            d.rect("785738",x+2,level-h+9,w-4,3)
            x+=w+2
        d.rect("684838",0,level,289,11)
        d.rect("36252a",0,level+11,289,8)
    d.rect("53332c",265,0,24,720)
    d.rect("975337",286,0,3,720)
    d.rect("39282c",0,571,870,150)
    d.rect("a66943",0,571,870,9)
    d.e("7a4238",186,554,52,15)
    d.rect("a0673c",179,393,13,157)
    d.e("d28d4b",186,502,29,30)
    d.e("fabc69",198,497,11,16)
    d.p("df7d33",(115,293),(255,293),(291,414),(79,414))
    d.p("ffbc58",(134,293),(237,293),(258,414),(111,414))
    d.e("ffdf84",185,414,106,11)
    halo(a,182,401,290,(86,49,11))
    # Bay window, city silhouettes catching sunset
    d.rect("b27d54",839,0,450,548)
    d.rect("3c3836",849,0,450,534)
    a[:510,870:]=gradient("e68256","fff7ad")[:510,:W-870]
    d.e("ffe7a2",1080,217,72)
    for i in range(150):
        x=rng.randint(862,1310)
        y=rng.randint(343,440)
        d.p("b47255",(x-40,y),(x,y-41),(x+40,y),(x+40,510),(x-40,510))
    for x in range(865,1300,78):
        y=rng.randint(310,420)
        d.rect("754545",x,y-30,14,39)
        d.p("64414a",(x-36,y),(x,y-35),(x+36,y),(x+36,510),(x-36,510))
        for xx in range(2):
            d.rect("ffb959",x+21*xx-17,y+14,11,19)
    for x in (870,998,1160):
        d.rect("694237",x,0,14,510)
    for y in (123,323):
        d.rect("634034",870,y,430,16)
    for flip in [-1,1]:
        x=1048+flip*212
        d.p("622f34",(x,0),(x-83*flip,0),(x-73*flip,138,x-43*flip,247,x-6*flip,308),(x-5*flip,308,x-48*flip,499,x-55*flip,724),(x+54*flip,724),(x+47*flip,0))
        d.p("a14b3e",(x-82*flip,0),(x-58*flip,0),(x-49*flip,183,x-11*flip,281,x-6*flip,308),(x-47*flip,251,x-78*flip,145,x-82*flip,0))
        d.rect("bb7c4c",x-18,307,47,19)
    # Potted ficus
    for i in range(13):
        x,y=rng.randint(1000,1270),rng.randint(240,480)
        d.p("373c36",(1155,543),(x,429,x,394,x,y),stroke=4)
        d.e(rng.choice(["253535","3b4738","484735"]),x,y,20,50,rng.randint(-60,60))
    d.p("843b34",(1083,498),(1232,498),(1211,628),(1106,628))
    d.rect("a95537",1075,492,161,22)
    d.rect("362832",996,628,300,96)
    halo(a,1070,190,542,(55,35,11))
    return cv.GaussianBlur(a,(15,15),3.7)


def face(d,t,lift):
    # Hair behind the jaw
    d.e("241f2a",-6,-36,146,140)
    d.e("271d28",-86,20,62,93,-29)
    d.e("2b1c28",82,-51,62,81)
    d.p("e48e5c",(-97,-77),(0,-116),(108,-82),(111,-15,107,9,119,38),(121,91,100,146,57,152),(-46,169,-118,109,-108,20))
    d.p("b75b48",(-98,-47),(-45,-65),(-41,-2,-66,46,-7,84),(87,159),(15,162),(-95,131,-106,90,-98,-47))
    # Key and rim lights
    d.p("ffc17c",(78,-81),(107,-58),(105,-5,107,6,118,35),(120,60,107,94,93,105),(103,61,97,30,85,11))
    d.e("dc7552",4,32,28,12,8)
    d.e("cf674a",-100,26,32,40,-18)
    d.e("873e3b",-99,26,16,24,-19)
    d.e("e99b67",-93,39,12,14)
    d.e("ffce66",-108,62,8,11,stroke=3)
    # Thick swept curls, reflected copper streaks
    for x,y,r in [(-120,-40,40),(-103,-93,54),(-59,-128,54),(-12,-130,59),(58,-140,66),(106,-124,43),(65,-92,33)]:
        d.e("2d2029",x,y,r)
        d.p("513039",(x-r*.76,y),(x-r*.64,y-r*.94,x+r*.2,y-r*.98,x+.78*r,y-.32*r),(x+.25*r,y-.87*r,x-.33*r,y-.67*r,x-.76*r,y))
    d.p("331e26",(-90,19),(-102,-119),(-14,-100),(50,-126),(4,-66,-44,-92,-73,-39))
    d.p("61332d",(-97,-120),(-32,-86,32,-175,89,-171),(28,-190,-11,-129,-97,-120))
    d.p("f79f50",(75,-204),(118,-199,117,-172,122,-166),(100,-189,97,-189,75,-204))
    # Brow, lids and eyeline
    blink=max(0.06,1-max(0,1-min(abs(t-a) for a in [1.01,2.88,4.16,6.83])/.106))
    for x,r in [(1,1),(82,-1)]:
        a=d.at(x,0)
        arch=lift*6
        a.p("48232a",(-29*r,-22-arch),(-19*r,-38-arch,-12*r,-40-arch,21*r,-28-arch),(23*r,-17-arch),(-5*r,-24-arch,-12*r,-30-arch,-29*r,-22-arch))
        a.e("fff0cc",0,4,22,12*blink)
        if blink>.35:
            yy=5+(1-lift)*3
            a.e("54302a",8,yy,10,10*blink)
            a.e("201d2d",8,yy,7,9*blink)
            a.e("fff9e5",11,yy-5,3)
        a.p("4b2628",(-23,4),(-12,5-17*blink,10,3-17*blink,22,4),stroke=4)
        a.p("ae5745",(-17,21),(-3,24,6,23,12,20),stroke=2)
    d.p("bc5238",(51,-9),(57,11),(72,39),(62,51,43,52,34,41),(48,41))
    d.p("ffb777",(55,-6),(72,39),(56,36))
    # Beard, smile and moustache
    d.p("40232b",(-81,-44),(-66,56,-48,75,-11,80),(22,74,20,55,46,63),(71,54,94,85,103,67),(116,37),(123,99,102,148,66,156),(8,173,-74,143,-83,59))
    d.p("5c3131",(-67,81),(-25,117,6,83,27,73),(3,114,-22,136,-67,81))
    d.p("dd8561",(17,92),(47,81,66,81,87,89-lift*8),(77,112,37,115,17,92))
    d.p("4b2026",(16,91),(26,99,68,99,87,88-lift*9),stroke=4)
    d.p("a4503e",(28,122),(52,131,84,120,99,105),(74,138,46,137,28,122))


def sleeve(d,coat,shift):
    pale,mid,dark,deep=("4979ae","264986","172e60","121f41") if coat else ("f88953","c34a33","942e31","6b2931")
    d.p(dark,(-102,-24),(-237,26,-287,23,-307,175),(-331,405),(353,425),(289,102),(267,27,190,15,100,-25))
    d.p(mid,(-99,-21),(-237,26,-288,31,-288,155),(-298,284),(-258,229),(-223,131),(-183,186),(-192,246),(-221,285),(-159,264),(-175,380),(240,368),(189,188),(248,53),(89,-28))
    d.p(deep,(-135,356),(-194,309,-168,205,-224,114),(-213,186),(-283,298),(-182,245))
    d.p(deep,(230,268),(171,225),(212,120),(192,53),(242,66))
    d.p(pale,(126,-11),(258,28,276,51,294,135),(277,94),(212,59))
    d.p(pale,(-281,90),(-241,28,-191,26,-105,-14),(-194,21))
    d.p(dark,(-92,-12),(-93,54,68,118,128,4),(92,-37))
    d.p(pale,(-100,-8),(-70,62,78,101,119,-4),(110,-23))
    if not coat:
        for i in range(-4,5):
            x=i*21+12
            y=41-.003*x*x
            d.p(dark,(x,y),(x+3,y+11),stroke=2)
        d.p(dark,(-174,291),(-53,321,57,277,127,275),(-55,323))
    else:
        d.p(deep,(-106,-10),(126,-5),(48,190))
        d.p("c8dae5",(-51,-17),(85,-21),(42,90))
        d.p("132c56",(-101,-14),(-209,48),(-146,67),(-176,100),(44,249))
        d.p("537bad",(-101,-21),(-196,42),(-105,70),(-157,102),(42,231))
        d.p("1e3e76",(99,-25),(194,34),(148,60),(191,91),(-1,246))
        d.p("7797ba",(110,-24),(192,35),(142,60),(184,94),(7,229),stroke=4)
        d.p("92aecf",(-100,-21),(-196,42),(-108,70),(-157,102),(42,231),stroke=4)
        d.p("132642",(32,221),(18,380),stroke=4)
        for i in range(3):
            for x in [-57,102]:
                y=210+i*69
                d.e("101b33",x,y+5,16)
                d.e("b5d5e8",x,y,14)
                d.e("6183a3",x+1,y+1,10)
                d.e("e8fbff",x-3,y-3,7)
                d.e("ffffff",x-8,y-7,4)


def hand(d,t,elbow):
    # Forearm follows a fixed elbow anchor below the frame, rolling as the wrist lifts.
    angle=math.atan2(max(144,elbow[1]-d.y),elbow[0]-d.x)-d.angle-math.pi/2
    a=d.at(0,0,angle)
    a.p("9b493c",(-41,15),(-37,113,-79,200,-85,510),(74,510),(92,232,44,114,42,12))
    a.p("e38857",(-35,14),(-21,121,-56,224,-64,481),(74,510),(92,232,44,114,42,12))
    a.p("ffb875",(41,39),(51,148,72,235,77,320),(67,296,29,150,41,39))
    # Thumb and palm
    d.e("de8053",1,15,51,58,8)
    d.e("b65d48",-40,-1,22,38,-24)
    d.e("e79862",-54,-33,17,25,-36)
    k=d.at(-35,-76,.08*math.sin(4*t))
    # Key with trefoil bow and notched bit
    k.rect("755239",-9,-91,19,114)
    k.rect("efad46",-7,-94,14,113)
    k.rect("ffdf73",-5,-94,4,113)
    k.p("f8bb48",(6,-88),(41,-88),(41,-60),(32,-60),(32,-70),(26,-70),(26,-57),(18,-57),(18,-70),(4,-70))
    k.rect("ffe989",0,-88,40,4)
    for y in [-54,-23,-17,7]:
        k.rect("d88939",-13,y,26,7)
        k.rect("ffdc6b",-13,y,26,3)
    for x,y in [(-12,135),(14,135),(0,155)]:
        k.e("743a2a",x,y,16,stroke=10)
        k.e("f5a640",x,y,16,stroke=8)
        k.e("ffe985",x-1,y-2,16,stroke=4)
    k.rect("ffdc68",-4,91,9,37)
    k.e("ffdc68",0,140,12)
    k.e("0e827d",0,140,8)
    k.e("99f8d3",-2,137,3)
    # Bent fingers, near-side silhouette and light on nails
    for j in range(4):
        x=-12+j*14
        y=-51+j*24
        a=d.at(x,y,-.09+j*.06)
        a.e("8c3d3a",2,3,34-j,17)
        a.e("df8251",2,0,34-j,14)
        a.e("f6a96a",-9,0,22-j,13)
        a.e("ffd295",-17,0,9,8)
    d.p("f49e62",(-46,-55),(-84,-44,-59,-2,-43,27),(-36,46,12,55,12,18),(11,-1,-39,-9,-34,-35),(-28,-49,-32,-53,-46,-55))
    d.e("ffd291",-46,-39,10,12,20)


def actor(t:float,coat:bool=False):
    lift=ease((t-2.55)/2.75)-.1*ease((t-6.3)/1.7)
    reach=ease((t-.3)/1.85)
    shift=27*reach-21*lift+7*math.sin(t*2.7)
    x=536+shift
    y=392+7*math.sin(t*2.3)+26*reach-35*lift
    fabric=Art(x=x,y=y)
    sleeve(fabric,coat,shift)
    skin=Art(x=x,y=y)
    skin.p("ae5140",(-83,-154),(-89,-8),(-46,67,86,67,103,-13),(86,-144))
    skin.p("d6794c",(-74,-123),(-68,-20),(-15,36,82,61,96,-11),(82,-93))
    face(skin.at(8*reach,-143+.6*(y-393),.07+.14*reach-.27*lift),t,lift)
    hx=700-134*reach+279*lift+11*math.sin(t*2)
    hy=886-254*reach-288*lift+11*math.sin(t*2.3)
    hand(skin.at(hx-x,hy-y,-.49+.55*lift),t,(841,830))
    return fabric.a,skin.a,(int(hx-70+38*lift),int(hy-149))


def over(img,layer):
    # RGB stored with premultiplied alpha by the antialiased rasterizer.
    base=cv.cvtColor(cv.bitwise_not(layer[:,:,3]),cv.COLOR_GRAY2RGB)
    return cv.add(layer[:,:,:3],cv.multiply(img,base,scale=1/255))


def source(t):
    cloth,skin,key=actor(t)
    protect=skin[:,:,3]
    person=cv.max(protect,cloth[:,:,3])
    mask=cv.bitwise_and(cloth[:,:,3],cv.threshold(protect,0,255,cv.THRESH_BINARY_INV)[1])
    img=over(over(room(),cloth),skin)
    return img,mask,person,protect,key





def snow(img,t,count=150,alpha=.72):
    rng=random.Random(384)
    layer=img.copy()
    d=Art(layer)
    for _ in range(count):
        radius=rng.uniform(.9,3.8)
        x=(rng.uniform(0,W)-18*radius*t+13*math.cos(1.7*t+radius*7))%W
        y=(rng.uniform(0,H)+26*radius*t)%H
        d.e("f0ffff",x,y,max(1,radius),radius*1.35,21)
    return cv.addWeighted(img,1-alpha,layer,alpha,0)


def sparkle(d,x,y,r,color):
    d.p(color,(x,y-r),(x+.11*r,y-.14*r),(x+.85*r,y),(x+.11*r,y+.14*r),(x,y+r),(x-.11*r,y+.14*r),(x-.85*r,y),(x-.11*r,y-.14*r))


@lru_cache
def winter():
    a=gradient("111c4d","91e3e1")
    d=Art(a)
    rng=random.Random(58)
    for _ in range(330):
        d.e("d0ffff",rng.randrange(W),rng.randrange(420),rng.choice((1,1,1,2)))
    d.e("ddfffa",806,218,101)
    halo(a,794,163,358,(94,147,168))
    for j,c in enumerate(["6488b1","436392","233d6a"]):
        for i in range(-1,7):
            x=i*210+rng.randrange(90)
            y=rng.randrange(213,349)+58*j
            d.p(c,(x-253,630),(x-66,y+84),(x,y),(x+34,y+57),(x+67,y+51),(x+245,597))
            d.p("b1dbf2",(x-82,y+100),(x,y),(x+22,y+38),(x+6,y+32),(x+12,y+48),(x-13,y+42))
    d.p("213259",(162,607),(388,464),(544,435),(905,428),(1115,607))
    for j,(x,y,s) in enumerate([(552,221,35),(770,175,29),(612,160,40),(490,296,29),(843,269,41),(676,99,53),(595,311,52),(763,275,37),(716,352,23)]):
        d.rect("7495be",x-s,y,2*s,495-y)
        d.rect("294974",x-s,y,1.3*s,495-y)
        d.rect("122651",x-s,y,s*.35,495-y)
        d.p("1c2958",(x-s*1.35,y+9),(x,y-2.32*s),(x+s*1.35,y+9))
        d.p("ceeafa",(x,y-2.32*s),(x+s*1.35,y+9),(x+s*.94,y+6))
        d.rect("b7e5ff",x-s*1.35,y+5,2.7*s,4)
        d.rect("141e46",x-s*1.14,y+13,2.28*s,7)
        for k in range(y+37,463,41):
            for m in (-.6,-.05,.6):
                d.rect(rng.choice(["ffbd76","ffda81","192a49"]),x+s*m-3,k,7,17)
        if j in (0,1,3,4,7):
            d.p("7b3b58",(x,y-2*s),(x,y-2*s-56),(x+45,y-2*s-66),(x,y-2*s-33))
        d.e("ffcb73",x,y-2.32*s,4)
    for j in range(86):
        x=rng.randint(0,W)
        pine(d,x,rng.randint(495,610),rng.randint(63,225) if x<440 or x>890 else rng.randint(32,87),"14264d")
    d.p("8ac3df",(0,539),(477,478,757,612,1280,501),(1280,720),(0,720))
    d.p("d9f9ff",(0,577),(389,507,900,676,1280,542),(1280,720),(0,720))
    d.p("8abdd5",(0,693),(641,724,992,526,1280,582),(1280,720),(0,720))
    d.p("5b8cb1",(341,720),(421,625,1045,627,627,519),(937,559,573,615,723,720))
    for x,s in [(54,475),(143,384),(197,285),(1150,400),(1263,613),(1086,243)]:
        pine(d,x,731,s,"101933")
    return a


@lru_cache
def hall():
    a=gradient("132340","3d4167")
    d=Art(a)
    # Distant mountains through three-leaf Gothic windows.
    for x in [171,589,1007]:
        d.p("668ec3",(x-154,505),(x-154,186),(x-138,85,x-42,39,x,-2),(x+42,39,x+138,85,x+154,186),(x+154,505))
        d.e("bfe9ff",x+56,189,63)
        for j in [-1,0,1]:
            x0=x+86*j
            d.p("9dc3ed",(x0-67,447),(x0-67,331),(x0-35,280),(x0,227-35*j),(x0+67,316),(x0+67,432))
            d.p("eef9ff",(x0-48,314-35*j),(x0,227-35*j),(x0+23,258-33*j),(x0-4,252-35*j),(x0-7,281-35*j))
        for i in range(12):
            pine(d,x-128+i*23,459,76+50*math.cos(i*1.2),"496cac")
            pine(d,x-110+i*21,486,62+32*math.cos(i*.9),"294674")
        d.rect("131f43",x-171,462,342,58)
        d.rect("93bfe4",x-156,460,315,5)
        for j in range(3):
            off=x+(j-1)*95
            start=183+38*abs(j-1)
            d.p("314574",(off-47,467),(off-47,start+35),(off-44,start,off-23,start-27,off,start-45),(off+23,start-27,off+44,start,off+47,start+35),(off+47,467),stroke=9)
        for k in (259,393):
            d.rect("314574",x-154,k,307,5)
        for delta in (0,TAU/3,2*TAU/3):
            d.e("2b3a68",x+20*math.sin(delta),91+20*math.cos(delta),16,stroke=6)
        d.e("263765",x,91,45,stroke=8)
        for off,col,sw in ((0,"b4dae7",5),(10,"1d3156",12),(22,"586f96",7),(32,"111933",15)):
            xx=x-154-off
            d.p(col,(xx,491),(xx,186),(xx+4,85,x-65,39,x,-off),(x+65,39,2*x-xx-4,85,2*x-xx,186),(2*x-xx,491),stroke=sw)
        halo(a,x+75,215,305,(25,57,79))
    # Marble floor
    d.rect("354672",0,502,W,218)
    for x in range(-1200,2660,248):
        d.p("1f305a",(x,720),(x+129,720),(680+(x-680)*.22,502),(680+(x-817)*.22,502))
    for y in [510,522,544,583,651]:
        d.rect("6477a4",0,y,W,3)
    d.p("672e51",(477,500),(733,500),(1085,720),(181,720))
    d.p("f6ae66",(702,501),(1026,720),stroke=4)
    # Pillars with gilded capital and banners
    for x in (-38,380,798,1216):
        d.rect("121b35",x-45,0,94,550)
        d.rect("354167",x+11,0,26,550)
        d.rect("748bb4",x+32,0,8,550)
        d.rect("46537b",x-40,0,7,550)
        for h in (47,56,452,489,534):
            d.rect("956a46",x-51,h,103,10)
            d.rect("f5c485",x-51,h,103,3)
        d.p("9e5e50",(x-38,58),(x+39,58),(x+39,346),(x,398),(x-38,346))
        d.p("721f42",(x-35,58),(x+35,58),(x+35,344),(x,391),(x-35,344))
        sparkle(d,x,162,28,"ebbe7c")
        d.p("f8cb84",(x-25,154),(x,112),(x+25,154),(x,215),(x-25,154),stroke=2)
    # Tall brass candelabra
    for x,y in [(104,380),(1140,349),(322,269),(924,266)]:
        d.rect("231d32",x-8,y+12,16,600-y)
        d.rect("994f3d",x-3,y+12,7,600-y)
        d.rect("e9984c",x-3,y+12,3,600-y)
        d.e("171d36",x,601,42,12)
        for j in (-1,0,1):
            dy=y+31*abs(j)
            xx=x+32*j
            d.p("7b503f",(x,y+128),(xx,y+115,xx,dy+47,xx,dy+33),stroke=6)
            d.rect("ffdb88",xx-6,dy,12,52)
            d.rect("8a5439",xx-13,dy+48,26,8)
            d.p("fff3ae",(xx,dy-1),(xx-18,dy-7,xx,dy-20,xx,dy-34),(xx,dy-19,xx+16,dy-10,xx,dy-1))
            halo(a,xx,dy-11,89,(72,39,13))
    return cv.GaussianBlur(a,(9,9),1.85)
