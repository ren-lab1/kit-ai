"""Pure window geometry calculations, independent of Qt."""

def resize_bounds(rect, delta, edges, minimum, maximum, area):
    x,y,w,h=rect
    dx,dy=delta
    left,top,right,bottom=edges
    ax,ay,aw,ah=area
    minw,minh=minimum
    maxw,maxh=maximum
    def limit(value,lo,hi):
        return max(lo,min(value,hi))
    if left:
        end=x+w
        x=limit(x+dx,max(ax,end-maxw),end-minw)
        w=end-x
    elif right:
        w=limit(w+dx,minw,min(maxw,ax+aw-x))
    if top:
        end=y+h
        y=limit(y+dy,max(ay,end-maxh),end-minh)
        h=end-y
    elif bottom:
        h=limit(h+dy,minh,min(maxh,ay+ah-y))
    return x,y,w,h


