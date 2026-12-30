"""Small offline chart renderer. A 2x indexed canvas is averaged into an RGB PNG."""
from base64 import b64decode
from functools import lru_cache
import json
import math
import struct
import zlib

from lettering import CHART_OUTLINES
from name_letters import NAME_PAGES
from brands import brand_id, brand_pixels, png_chunk


@lru_cache(maxsize=1)
def chart_fonts():
    faces=json.loads(zlib.decompress(b64decode(CHART_OUTLINES)))
    return [faces[0],faces[1],{**faces[0],**faces[2]},{**faces[1],**faces[3]}]


@lru_cache(maxsize=12)
def _name_page(number):
    return zlib.decompress(b64decode(NAME_PAGES[number]))


def prepare_title_letters(name):
    """Extend the two bold faces only for the glyphs used by this nickname."""
    faces=chart_fonts()
    for char in set(name)-faces[1].keys():
        number,index=divmod(ord(char),256)
        if number not in NAME_PAGES:
            return False
        page=_name_page(number)
        start,end=struct.unpack_from(">II",page,index*4)
        if start==end:
            return False
        record=page[257*4+start:257*4+end]
        width=struct.unpack_from(">H",record)[0]
        pos,paths=2,[]
        while pos<len(record):
            n=struct.unpack_from(">H",record,pos)[0]
            pos+=2
            paths.append([((record[i]-24)*5,(record[i+1]-45)*5) for i in range(pos,pos+2*n,2)])
            pos+=2*n
        faces[1][char]=faces[3][char]=(width,paths)
    return True


class Poster:
    """Coordinates are in output pixels. Text is positioned by its optical centre line."""
    def __init__(self,height=1080,background="ffffff",width=1080):
        self.width=width
        self.height=height
        self.pitch=2*self.width
        self.pixels=bytearray(self.pitch*height*2)
        self.palette={background:0}
        self.labels=[]
        self.logos=[]
        self.missing=set()
        self.frame()

    def frame(self,x=0,y=0,scale=1):
        self.ox=2*x
        self.oy=2*y
        self.scale=2*scale

    def _color(self,color):
        return bytes([self.palette.setdefault(color,len(self.palette))])

    def _span(self,y,left,right,pixel):
        a=max(0,round(left))
        b=min(self.pitch,round(right))
        if a<b and 0<=y<self.height*2:
            i=y*self.pitch
            self.pixels[i+a:i+b]=pixel*(b-a)

    def rect(self,x,y,w,h,color):
        scale=self.scale
        x0=max(0,round(self.ox+x*scale))
        x1=min(self.pitch,round(self.ox+(x+w)*scale))
        if x1<=x0:
            return
        line=self._color(color)*(x1-x0)
        for row in range(max(0,round(self.oy+y*scale)),min(self.height*2,round(self.oy+(y+h)*scale))):
            a=row*self.pitch
            self.pixels[a+x0:a+x1]=line

    def disc(self,x,y,r,color):
        pixel=self._color(color)
        x=self.ox+x*self.scale
        y=self.oy+y*self.scale
        r=r*self.scale
        for j in range(round(y-r),round(y+r)):
            span=math.sqrt(max(0,r*r-(j+.5-y)**2))
            self._span(j,x-span,x+span,pixel)

    def _fill(self,paths,pixel):
        # Even-odd winding, pixel centres and half-open edge intervals.
        scan={}
        for path in paths:
            x0,y0=path[-1]
            for x,y in path:
                if y!=y0:
                    start=math.ceil(min(y0,y)-.5)
                    end=math.ceil(max(y0,y)-.5)
                    slope=(x-x0)/(y-y0)
                    pos=x0+(start+.5-y0)*slope
                    for j in range(start,end):
                        scan.setdefault(j,[]).append(pos)
                        pos+=slope
                x0,y0=x,y
        for y,points in scan.items():
            points.sort()
            for i in range(1,len(points),2):
                self._span(y,points[i-1],points[i],pixel)

    def ellipse_ring(self,x,y,rx,ry,weight,color):
        pixel=self._color(color)
        x,y=self.ox+x*self.scale,self.oy+y*self.scale
        a,b=rx*self.scale,ry*self.scale
        c,d=a-weight*self.scale,b-weight*self.scale
        for j in range(round(y-b),round(y+b)):
            off=j+.5-y
            right=a*math.sqrt(max(0,1-(off/b)**2))
            if abs(off)>=d or c<=0:
                self._span(j,x-right,x+right,pixel)
            else:
                gap=c*math.sqrt(1-(off/d)**2)
                self._span(j,x-right,x-gap,pixel)
                self._span(j,x+gap,x+right,pixel)

    def poly(self,points,color):
        self._fill([[(self.ox+x*self.scale,self.oy+y*self.scale) for x,y in points]],self._color(color))

    def line(self,x,y,u,v,weight,color):
        d=math.hypot(u-x,v-y)
        if d==0:
            return
        a,b=(v-y)*weight/2/d,(x-u)*weight/2/d
        self.poly([(x+a,y+b),(u+a,v+b),(u-a,v-b),(x-a,y-b)],color)

    def arc(self,x,y,r,width,start,end,color):
        # Angles start at twelve o'clock.
        count=max(2,math.ceil(abs(end-start)*r/6))
        angles=[start+(end-start)*i/count for i in range(count+1)]
        self.poly([(x+rr*math.sin(a),y-rr*math.cos(a)) for rr,aa in
                   ((r+width/2,angles),(r-width/2,reversed(angles))) for a in aa],color)

    def text(self,x,y,message,size,color,bold=True,align="left",limit=None,track=0):
        message=str(message)
        self.labels.append(message)
        font=chart_fonts()[int(bold)]
        self.missing.update(c for c in message if c not in font)
        glyphs=[font.get(c,font['?']) for c in message]
        units=sum(g[0]+track for g in glyphs)-track
        if limit and units>0:
            size=min(size,limit*1000/units)
        width=units*size/1000
        if align=="right":
            x-=width
        elif align=="center":
            x-=width/2
        base=self.oy+(y+size*.37)*self.scale
        pos=self.ox+x*self.scale
        factor=size*self.scale/1000
        pixel=self._color(color)
        for advance,contours in glyphs:
            if contours:
                self._fill([[(pos+a*factor,base-b*factor) for a,b in contour]
                            for contour in contours if contour],pixel)
            pos+=(advance+track)*factor
        return width

    def logo(self,key,x,y,size,tile=True):
        """Queue a centred, full-colour logo in the current card's coordinate frame."""
        if not key:
            return
        if tile:
            r=size*.22
            d=size/2-r
            self.rect(x-d,y-size/2,2*d,size,"FFFFFF")
            self.rect(x-size/2,y-d,size,2*d,"FFFFFF")
            for dx in (-d,d):
                for dy in (-d,d):
                    self.disc(x+dx,y+dy,r,"FFFFFF")
        side=max(1,round(size*self.scale/2*(.78 if tile else 1)))
        self.logos.append((key,round((self.ox+x*self.scale-side)/2),
                           round((self.oy+y*self.scale-side)/2),side))

    def partner_logos(self,vendor,client,x,y,size):
        keys=[brand_id("vendor",vendor),brand_id("client",client)]
        left=x
        for key in dict.fromkeys(keys):
            if key:
                self.logo(key,x+size/2,y,size)
                x+=size*1.16
        return x-left

    def _overlay(self,row,y):
        # Composite after palette expansion to preserve gradients and transparency.
        for key,left,top,side in self.logos:
            if not top<=y<top+side:
                continue
            pixels=brand_pixels(key,side)
            for x in range(max(0,left),min(self.width,left+side)):
                i=4*((y-top)*side+x-left)
                a=pixels[i+3]
                if not a:
                    continue
                j=1+3*x
                for c in range(3):
                    row[j+c]=(pixels[i+c]*a+row[j+c]*(255-a)+127)//255

    def _rgb_rows(self):
        # Each two-byte lane represents a pair of adjacent pixels. Sum four colour
        # samples in the lane, then round to the nearest byte without cross-lane carry.
        width=self.width
        mask=int.from_bytes(b'\xff\x00'*width,'little')
        bias=int.from_bytes(b'\x02\x00'*width,'little')
        tables=[bytes(bytes.fromhex(c)[ch] for c in self.palette).ljust(256,b'\0') for ch in range(3)]
        row=bytearray(1+width*3)
        for start in range(0,len(self.pixels),self.pitch*2):
            a=self.pixels[start:start+self.pitch]
            b=self.pixels[start+self.pitch:start+2*self.pitch]
            for channel,lut in enumerate(tables):
                u=int.from_bytes(a.translate(lut),'little')
                v=int.from_bytes(b.translate(lut),'little')
                total=(u&mask)+((u>>8)&mask)+(v&mask)+((v>>8)&mask)+bias
                row[1+channel::3]=(total>>2).to_bytes(self.pitch,'little')[::2]
            self._overlay(row,start//(2*self.pitch))
            yield row

    def save(self,path):
        """Only pixel data is written. No EXIF, text comments, paths or internal labels."""
        compressor=zlib.compressobj(5)
        data=bytearray()
        for row in self._rgb_rows():
            data.extend(compressor.compress(row))
        data.extend(compressor.flush())
        header=struct.pack(">IIBBBBB",self.width,self.height,8,2,0,0,0)
        with path.open("xb") as f:
            f.write(b'\x89PNG\r\n\x1a\n')
            f.write(png_chunk(b'IHDR',header))
            f.write(png_chunk(b'IDAT',data))
            f.write(png_chunk(b'IEND',b''))
