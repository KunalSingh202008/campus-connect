from datetime import datetime, timedelta, timezone
from enum import Enum
import io, os, secrets, json, re
from contextlib import asynccontextmanager

import qrcode
import httpx
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker
from app.official_clubs import OFFICIAL_CLUBS, club_payload

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./campusconnect.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-change-this-secret")
ALGORITHM = "HS256"
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

class Base(DeclarativeBase): pass
class GlobalRole(str, Enum): SUPER_ADMIN="super_admin"; COLLEGE_ADMIN="college_admin"; FACULTY="faculty"; STUDENT="student"
class EventStatus(str, Enum): DRAFT="draft"; PENDING="pending"; APPROVED="approved"; REJECTED="rejected"; PUBLISHED="published"; COMPLETED="completed"

class User(Base):
    __tablename__="users"
    id: Mapped[int]=mapped_column(primary_key=True); email: Mapped[str]=mapped_column(String(255),unique=True,index=True); name: Mapped[str]=mapped_column(String(160)); password_hash: Mapped[str]=mapped_column(String(255)); global_role: Mapped[str]=mapped_column(String(32),default="student"); department: Mapped[str]=mapped_column(String(120),default=""); year: Mapped[str]=mapped_column(String(20),default=""); phone: Mapped[str]=mapped_column(String(30),default=""); active: Mapped[bool]=mapped_column(Boolean,default=True)
class Club(Base):
    __tablename__="clubs"
    id: Mapped[int]=mapped_column(primary_key=True); name: Mapped[str]=mapped_column(String(140),unique=True); category: Mapped[str]=mapped_column(String(80)); description: Mapped[str]=mapped_column(Text); accent: Mapped[str]=mapped_column(String(30),default="#8b5cf6"); demo: Mapped[bool]=mapped_column(Boolean,default=False); official_url: Mapped[str]=mapped_column(String(300),default=""); image_url: Mapped[str]=mapped_column(String(600),default=""); recruitment_info: Mapped[str]=mapped_column(Text,default=""); skills_json: Mapped[str]=mapped_column(Text,default="[]"); benefits_json: Mapped[str]=mapped_column(Text,default="[]"); events_json: Mapped[str]=mapped_column(Text,default="[]"); gallery_json: Mapped[str]=mapped_column(Text,default="[]"); videos_json: Mapped[str]=mapped_column(Text,default="[]"); contacts_json: Mapped[str]=mapped_column(Text,default="[]"); recruitment_open: Mapped[bool]=mapped_column(Boolean,default=False)
class Membership(Base):
    __tablename__="memberships"
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); club_id: Mapped[int]=mapped_column(ForeignKey("clubs.id")); role: Mapped[str]=mapped_column(String(40),default="member"); status: Mapped[str]=mapped_column(String(20),default="active"); joined_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None))
    user=relationship(User); club=relationship(Club)
class Leadership(Base):
    __tablename__="leadership_history"
    id: Mapped[int]=mapped_column(primary_key=True); membership_id: Mapped[int]=mapped_column(ForeignKey("memberships.id")); title: Mapped[str]=mapped_column(String(80)); started_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None)); ended_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
class FacultyAssignment(Base):
    __tablename__="faculty_assignments"
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); club_id: Mapped[int]=mapped_column(ForeignKey("clubs.id")); title: Mapped[str]=mapped_column(String(80),default="Faculty Coordinator")
class Event(Base):
    __tablename__="events"
    id: Mapped[int]=mapped_column(primary_key=True); club_id: Mapped[int]=mapped_column(ForeignKey("clubs.id")); created_by: Mapped[int]=mapped_column(ForeignKey("users.id")); title: Mapped[str]=mapped_column(String(180)); description: Mapped[str]=mapped_column(Text); venue: Mapped[str]=mapped_column(String(180)); starts_at: Mapped[datetime]=mapped_column(DateTime); capacity: Mapped[int]=mapped_column(Integer,default=100); status: Mapped[str]=mapped_column(String(24),default="draft"); created_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None)); club=relationship(Club)
class Registration(Base):
    __tablename__="registrations"
    id: Mapped[int]=mapped_column(primary_key=True); event_id: Mapped[int]=mapped_column(ForeignKey("events.id")); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); token: Mapped[str]=mapped_column(String(64),unique=True,default=lambda:secrets.token_urlsafe(24)); attended_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True); certificate_code: Mapped[str|None]=mapped_column(String(40),nullable=True); __table_args__=(__import__("sqlalchemy").UniqueConstraint("event_id","user_id",name="uq_event_user"),)
class Announcement(Base):
    __tablename__="announcements"
    id: Mapped[int]=mapped_column(primary_key=True); author_id: Mapped[int]=mapped_column(ForeignKey("users.id")); club_id: Mapped[int|None]=mapped_column(ForeignKey("clubs.id"),nullable=True); title: Mapped[str]=mapped_column(String(180)); body: Mapped[str]=mapped_column(Text); created_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None))
class Notification(Base):
    __tablename__="notifications"
    id: Mapped[int]=mapped_column(primary_key=True); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); message: Mapped[str]=mapped_column(String(300)); read: Mapped[bool]=mapped_column(Boolean,default=False); created_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None))
class RecruitmentApplication(Base):
    __tablename__="recruitment_applications"
    id: Mapped[int]=mapped_column(primary_key=True); club_id: Mapped[int]=mapped_column(ForeignKey("clubs.id")); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); interest_area: Mapped[str]=mapped_column(String(120)); skills: Mapped[str]=mapped_column(Text); motivation: Mapped[str]=mapped_column(Text); status: Mapped[str]=mapped_column(String(24),default="submitted"); created_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None)); club=relationship(Club); user=relationship(User); __table_args__=(__import__("sqlalchemy").UniqueConstraint("club_id","user_id",name="uq_recruit_applicant"),)
class ClubMessage(Base):
    __tablename__="club_messages"
    id: Mapped[int]=mapped_column(primary_key=True); club_id: Mapped[int]=mapped_column(ForeignKey("clubs.id")); user_id: Mapped[int]=mapped_column(ForeignKey("users.id")); body: Mapped[str]=mapped_column(String(2000)); created_at: Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None)); user=relationship(User)

class UserOut(BaseModel): model_config=ConfigDict(from_attributes=True); id:int; email:str; name:str; global_role:str; department:str; year:str; phone:str
class ClubIn(BaseModel): name:str; category:str; description:str; accent:str="#8b5cf6"
class EventIn(BaseModel): club_id:int; title:str; description:str; venue:str; starts_at:datetime; capacity:int=Field(gt=0,le=100000)
class AnnouncementIn(BaseModel): title:str; body:str; club_id:int|None=None
class ApplicationIn(BaseModel): interest_area:str=Field(min_length=2,max_length=120); skills:str=Field(min_length=2,max_length=1200); motivation:str=Field(min_length=20,max_length=2500)
class ChatIn(BaseModel): message:str=Field(min_length=2,max_length=1200)
class MessageIn(BaseModel): body:str=Field(min_length=1,max_length=2000)

@asynccontextmanager
async def lifespan(app):
    seed()
    yield
app=FastAPI(title="CampusConnect API",version="1.0.0",description="Club and event management API for ABES Engineering College",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174").split(","),allow_origin_regex=r"https?://(localhost|127\.0\.0\.1):517\d",allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
def db():
    s=SessionLocal()
    try: yield s
    finally: s.close()
def current_user(token:str=Depends(oauth),s:Session=Depends(db)):
    try: uid=jwt.decode(token,JWT_SECRET,algorithms=[ALGORITHM])["sub"]
    except (JWTError,KeyError): raise HTTPException(401,"Invalid or expired session")
    user=s.get(User,int(uid))
    if not user or not user.active: raise HTTPException(401,"Account unavailable")
    return user
def admin(u:User):
    if u.global_role not in ("super_admin","college_admin"): raise HTTPException(403,"College admin access required")
def club_access(s:Session,u:User,cid:int,roles=("club_head","sub_head","core_team")):
    if u.global_role in ("super_admin","college_admin"): return
    if not s.query(Membership).filter_by(user_id=u.id,club_id=cid,status="active").filter(Membership.role.in_(roles)).first(): raise HTTPException(403,"Club leadership access required")
def notify(s:Session,uid:int,msg:str): s.add(Notification(user_id=uid,message=msg))

def seed():
    with SessionLocal() as s:
        a=s.query(User).filter_by(email="admin@campusconnect.demo").first()
        if not a:
            a=User(email="admin@campusconnect.demo",name="Demo Admin",password_hash=pwd.hash("CampusDemo2026!"),global_role="college_admin",department="Administration"); s.add(a); s.flush()
        legacy=s.query(Club).filter_by(demo=True).order_by(Club.id).all()
        for index,item in enumerate(OFFICIAL_CLUBS):
            url="https://www.abes.ac.in/"+item["slug"]
            club=s.query(Club).filter_by(official_url=url).first()
            if not club and index<len(legacy): club=legacy[index]
            if not club:
                club=Club(name=item["name"],category=item["category"],description=item["description"]); s.add(club)
            for key,value in club_payload(item).items(): setattr(club,key,value)
            if not club.recruitment_open: club.recruitment_open=False
        s.flush()
        demo_club=s.query(Club).filter_by(official_url="https://www.abes.ac.in/SDC.html").first()
        if demo_club and not s.query(Event).filter_by(title="CampusConnect Demo Meetup").first():
            s.add(Event(club_id=demo_club.id,created_by=a.id,title="CampusConnect Demo Meetup",description="Clearly labeled demo content for exploring event registration.",venue="Demo venue",starts_at=datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(days=14),capacity=80,status="published"))
        s.commit()

@app.get("/api/health")
def health(): return {"status":"ok","service":"CampusConnect API"}
@app.post("/api/auth/token")
def token(form:OAuth2PasswordRequestForm=Depends(),s:Session=Depends(db)):
    u=s.query(User).filter_by(email=form.username.lower()).first()
    if not u or not pwd.verify(form.password,u.password_hash): raise HTTPException(401,"Email or password is incorrect")
    return {"access_token":jwt.encode({"sub":str(u.id),"exp":datetime.now(timezone.utc)+timedelta(hours=10)},JWT_SECRET,algorithm=ALGORITHM),"token_type":"bearer"}
@app.get("/api/auth/me",response_model=UserOut)
def me(u:User=Depends(current_user)): return u
@app.post("/api/auth/register",response_model=UserOut)
def register(data:dict,s:Session=Depends(db)):
    email=str(data.get("email","")).lower().strip(); name=str(data.get("name","")).strip(); password=str(data.get("password",""))
    if not re.fullmatch(r"[a-z][a-z0-9._-]*\.\d{2}b\d{8}@abes\.ac\.in",email): raise HTTPException(422,"Use your ABES student email, for example name.25b01011100@abes.ac.in")
    if len(password)<10: raise HTTPException(422,"Password must contain at least 10 characters")
    if not name or s.query(User).filter_by(email=email).first(): raise HTTPException(409,"Name is required or account already exists")
    u=User(email=email,name=name,password_hash=pwd.hash(password),global_role="student"); s.add(u); s.commit(); s.refresh(u); return u
@app.get("/api/clubs")
def clubs(s:Session=Depends(db)):
    return [{"id":c.id,"name":c.name,"category":c.category,"description":c.description,"accent":c.accent,"demo":c.demo,"official_url":c.official_url,"image_url":c.image_url,"recruitment_info":c.recruitment_info,"recruitment_open":c.recruitment_open,"skills":json.loads(c.skills_json or "[]"),"benefits":json.loads(c.benefits_json or "[]"),"events":json.loads(c.events_json or "[]"),"gallery":json.loads(c.gallery_json or "[]"),"videos":json.loads(c.videos_json or "[]"),"contacts":json.loads(c.contacts_json or "[]"),"members":s.query(Membership).filter_by(club_id=c.id,status="active").count()} for c in s.query(Club).order_by(Club.category,Club.name).all()]
@app.post("/api/clubs")
def create_club(data:ClubIn,s:Session=Depends(db),u:User=Depends(current_user)):
    admin(u); c=Club(**data.model_dump(),demo=False); s.add(c); s.commit(); s.refresh(c); return {"id":c.id,"name":c.name}
@app.get("/api/clubs/{cid}/members")
def members(cid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    if u.global_role=="student" and not s.query(Membership).filter_by(user_id=u.id,club_id=cid).first(): raise HTTPException(403,"Club member access required")
    return [{"id":m.id,"user":UserOut.model_validate(m.user),"role":m.role,"status":m.status,"joined_at":m.joined_at} for m in s.query(Membership).filter_by(club_id=cid).all()]
@app.post("/api/clubs/{cid}/join")
def join(cid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    if not s.get(Club,cid): raise HTTPException(404,"Club not found")
    m=s.query(Membership).filter_by(user_id=u.id,club_id=cid).first()
    if m: raise HTTPException(409,"You already have a membership request")
    s.add(Membership(user_id=u.id,club_id=cid,status="pending")); notify(s,u.id,"Your club membership request was sent."); s.commit(); return {"status":"pending"}
@app.post("/api/clubs/{cid}/recruitment/applications")
def apply_recruitment(cid:int,data:ApplicationIn,s:Session=Depends(db),u:User=Depends(current_user)):
    c=s.get(Club,cid)
    if not c: raise HTTPException(404,"Club not found")
    if not c.recruitment_open: raise HTTPException(409,"Recruitment is not open for this club right now")
    if s.query(RecruitmentApplication).filter_by(club_id=cid,user_id=u.id).first(): raise HTTPException(409,"You already applied to this recruitment round")
    a=RecruitmentApplication(club_id=cid,user_id=u.id,interest_area=data.interest_area,skills=data.skills,motivation=data.motivation)
    s.add(a); s.flush()
    leaders=s.query(Membership).filter_by(club_id=cid,status="active").filter(Membership.role.in_(["club_head","sub_head","core_team"])).all()
    if not leaders:
        for admin_user in s.query(User).filter(User.global_role.in_(["super_admin","college_admin"])).all(): notify(s,admin_user.id,f"New recruitment application for {c.name}.")
    else:
        for leader in leaders: notify(s,leader.user_id,f"New recruitment application for {c.name}.")
    s.commit(); return {"id":a.id,"status":a.status,"submitted_at":a.created_at}
@app.get("/api/clubs/{cid}/recruitment/applications")
def recruitment_applications(cid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    if not s.get(Club,cid): raise HTTPException(404,"Club not found")
    club_access(s,u,cid)
    return [{"id":a.id,"student":{"id":a.user.id,"name":a.user.name,"email":a.user.email,"department":a.user.department,"year":a.user.year},"interest_area":a.interest_area,"skills":a.skills,"motivation":a.motivation,"status":a.status,"created_at":a.created_at} for a in s.query(RecruitmentApplication).filter_by(club_id=cid).order_by(RecruitmentApplication.created_at.desc()).all()]
@app.post("/api/clubs/{cid}/recruitment/open")
def recruitment_toggle(cid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    c=s.get(Club,cid)
    if not c: raise HTTPException(404,"Club not found")
    club_access(s,u,cid)
    c.recruitment_open=bool(data.get("open",False)); s.commit()
    return {"club_id":cid,"recruitment_open":c.recruitment_open}
@app.post("/api/clubs/{cid}/recruitment/applications/{aid}/decision")
def application_decision(cid:int,aid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    club_access(s,u,cid); a=s.get(RecruitmentApplication,aid)
    if not a or a.club_id!=cid: raise HTTPException(404,"Application not found")
    new_status=data.get("status")
    if new_status not in ("reviewing","interview","accepted","rejected"): raise HTTPException(422,"Use reviewing, interview, accepted, or rejected")
    a.status=new_status; notify(s,a.user_id,f"Your {s.get(Club,cid).name} recruitment application is now {new_status}.")
    if new_status=="accepted" and not s.query(Membership).filter_by(user_id=a.user_id,club_id=cid).first(): s.add(Membership(user_id=a.user_id,club_id=cid,role="member",status="active"))
    s.commit(); return {"id":aid,"status":a.status}
@app.get("/api/clubs/{cid}/messages")
def club_messages(cid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    if not s.query(Membership).filter_by(user_id=u.id,club_id=cid,status="active").first() and u.global_role not in ("super_admin","college_admin"): raise HTTPException(403,"Approved club membership is required")
    return [{"id":m.id,"student":m.user.name,"user_id":m.user_id,"body":m.body,"created_at":m.created_at} for m in s.query(ClubMessage).filter_by(club_id=cid).order_by(ClubMessage.created_at.asc()).limit(200).all()]
@app.post("/api/clubs/{cid}/messages")
def post_club_message(cid:int,data:MessageIn,s:Session=Depends(db),u:User=Depends(current_user)):
    if not s.query(Membership).filter_by(user_id=u.id,club_id=cid,status="active").first() and u.global_role not in ("super_admin","college_admin"): raise HTTPException(403,"Approved club membership is required")
    m=ClubMessage(club_id=cid,user_id=u.id,body=data.body.strip()); s.add(m); s.commit(); s.refresh(m)
    return {"id":m.id,"student":u.name,"user_id":u.id,"body":m.body,"created_at":m.created_at}
@app.post("/api/clubs/{cid}/members/{mid}/role")
def set_role(cid:int,mid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    club_access(s,u,cid); m=s.get(Membership,mid)
    if not m or m.club_id!=cid: raise HTTPException(404,"Membership not found")
    role=str(data.get("role","member")); allowed={"member","club_head","sub_head","core_team"}
    if role not in allowed: raise HTTPException(422,"Invalid club role")
    member_status=str(data.get("status",m.status))
    if member_status not in {"pending","active","rejected"}: raise HTTPException(422,"Invalid membership status")
    if u.global_role not in ("super_admin","college_admin") and role in {"club_head","sub_head"}: raise HTTPException(403,"Only a college admin can assign club heads or sub-heads")
    if m.role in allowed-{"member"}: s.add(Leadership(membership_id=m.id,title=m.role))
    m.role=role; m.status=member_status; s.commit(); return {"id":m.id,"role":m.role,"status":m.status}
@app.post("/api/clubs/{cid}/faculty")
def assign_faculty(cid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    admin(u); f=s.get(User,int(data["user_id"]));
    if not f or f.global_role!="faculty": raise HTTPException(422,"Select an existing faculty profile")
    row=FacultyAssignment(user_id=f.id,club_id=cid,title=data.get("title","Faculty Coordinator")); s.add(row); s.commit(); return {"id":row.id}
@app.get("/api/events")
def events(status_filter:str|None=None,s:Session=Depends(db)):
    q=s.query(Event)
    if status_filter: q=q.filter_by(status=status_filter)
    else: q=q.filter(Event.status.in_(["published","approved","completed"]))
    return [{"id":e.id,"club_id":e.club_id,"club":e.club.name,"title":e.title,"description":e.description,"venue":e.venue,"starts_at":e.starts_at,"capacity":e.capacity,"registered":s.query(Registration).filter_by(event_id=e.id).count(),"status":e.status} for e in q.order_by(Event.starts_at).all()]
@app.post("/api/events")
def create_event(data:EventIn,s:Session=Depends(db),u:User=Depends(current_user)):
    club_access(s,u,data.club_id); e=Event(**data.model_dump(),created_by=u.id,status="pending"); s.add(e); s.flush()
    assignments=s.query(FacultyAssignment).filter_by(club_id=e.club_id).all()
    for a in assignments: notify(s,a.user_id,f"Event '{e.title}' is awaiting approval.")
    s.commit(); return {"id":e.id,"status":e.status}
@app.post("/api/events/{eid}/decision")
def decide_event(eid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    e=s.get(Event,eid)
    if not e: raise HTTPException(404,"Event not found")
    if u.global_role in ("super_admin","college_admin"):
        pass
    elif u.global_role=="faculty":
        if not s.query(FacultyAssignment).filter_by(user_id=u.id,club_id=e.club_id).first(): raise HTTPException(403,"Faculty assignment for this club is required")
    else:
        club_access(s,u,e.club_id)
    decision=data.get("status")
    if decision not in ("approved","rejected","published"): raise HTTPException(422,"Use approved, rejected, or published")
    if decision=="published" and e.status!="approved": raise HTTPException(409,"Approve the event before publishing")
    e.status=decision
    for m in s.query(Membership).filter_by(club_id=e.club_id,status="active"): notify(s,m.user_id,f"Event update: {e.title} is {decision}.")
    s.commit(); return {"id":e.id,"status":e.status}
@app.post("/api/events/{eid}/register")
def register_event(eid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    e=s.get(Event,eid)
    if not e or e.status!="published": raise HTTPException(404,"Published event not found")
    if s.query(Registration).filter_by(event_id=eid,user_id=u.id).first(): raise HTTPException(409,"You are already registered")
    if s.query(Registration).filter_by(event_id=eid).count()>=e.capacity: raise HTTPException(409,"Event is at capacity")
    r=Registration(event_id=eid,user_id=u.id); s.add(r); notify(s,u.id,f"You are registered for {e.title}."); s.commit(); return {"registration_id":r.id,"qr":f"/api/registrations/{r.id}/qr"}
@app.get("/api/registrations/{rid}/qr")
def qr(rid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    r=s.get(Registration,rid)
    if not r or r.user_id!=u.id and u.global_role not in ("super_admin","college_admin","faculty"): raise HTTPException(404,"Registration not found")
    image=qrcode.make(r.token); buf=io.BytesIO(); image.save(buf,format="PNG"); buf.seek(0); return StreamingResponse(buf,media_type="image/png")
@app.post("/api/events/{eid}/attendance")
def attendance(eid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    club_access(s,u,s.get(Event,eid).club_id if s.get(Event,eid) else -1)
    r=s.query(Registration).filter_by(event_id=eid,token=data.get("token")).first()
    if not r: raise HTTPException(404,"Registration QR is invalid for this event")
    if r.attended_at: raise HTTPException(409,"Attendance already recorded")
    r.attended_at=datetime.now(timezone.utc).replace(tzinfo=None); s.commit(); return {"attended":True,"student":r.user_id}
@app.post("/api/events/{eid}/certificates")
def certificate(eid:int,data:dict,s:Session=Depends(db),u:User=Depends(current_user)):
    e=s.get(Event,eid)
    if not e: raise HTTPException(404,"Event not found")
    club_access(s,u,e.club_id)
    r=s.query(Registration).filter_by(event_id=eid,user_id=int(data["user_id"])).first()
    if not r or not r.attended_at: raise HTTPException(409,"Certificate requires recorded attendance")
    r.certificate_code=r.certificate_code or f"CC-{eid:03d}-{r.id:05d}"; s.commit(); return {"code":r.certificate_code,"event":e.title,"student":r.user_id}
@app.get("/api/announcements")
def announcements(s:Session=Depends(db)):
    return [{"id":a.id,"title":a.title,"body":a.body,"club_id":a.club_id,"created_at":a.created_at} for a in s.query(Announcement).order_by(Announcement.created_at.desc()).limit(30)]
@app.post("/api/announcements")
def announcement(data:AnnouncementIn,s:Session=Depends(db),u:User=Depends(current_user)):
    if data.club_id: club_access(s,u,data.club_id)
    else: admin(u)
    a=Announcement(**data.model_dump(),author_id=u.id); s.add(a); s.flush()
    q=s.query(Membership.user_id).filter_by(status="active")
    if data.club_id:q=q.filter_by(club_id=data.club_id)
    for (uid,) in q.distinct().all(): notify(s,uid,f"New announcement: {data.title}")
    s.commit(); return {"id":a.id}
@app.get("/api/notifications")
def notifications(s:Session=Depends(db),u:User=Depends(current_user)):
    return [{"id":n.id,"message":n.message,"read":n.read,"created_at":n.created_at} for n in s.query(Notification).filter_by(user_id=u.id).order_by(Notification.created_at.desc()).all()]
@app.post("/api/notifications/{nid}/read")
def read_notification(nid:int,s:Session=Depends(db),u:User=Depends(current_user)):
    n=s.get(Notification,nid)
    if not n or n.user_id!=u.id: raise HTTPException(404,"Notification not found")
    n.read=True;s.commit();return {"read":True}
@app.get("/api/analytics")
def analytics(s:Session=Depends(db),u:User=Depends(current_user)):
    admin(u)
    return {"students":s.query(User).filter_by(global_role="student").count(),"clubs":s.query(Club).count(),"memberships":s.query(Membership).filter_by(status="active").count(),"events":s.query(Event).count(),"registrations":s.query(Registration).count(),"attendance":s.query(Registration).filter(Registration.attended_at.is_not(None)).count()}
@app.post("/api/chat")
async def club_chat(data:ChatIn,s:Session=Depends(db),u:User=Depends(current_user)):
    if u.global_role!="student": raise HTTPException(403,"Student access required")
    clubs=s.query(Club).order_by(Club.name).all(); question=data.message.strip()
    catalog=[{"club":c.name,"category":c.category,"about":c.description,"events":json.loads(c.events_json or "[]"),"skills":json.loads(c.skills_json or "[]"),"benefits":json.loads(c.benefits_json or "[]"),"recruitment":c.recruitment_info,"official_page":c.official_url} for c in clubs]
    key=os.getenv("CAMPUS_CHAT_API_KEY"); endpoint=os.getenv("CAMPUS_CHAT_API_URL","https://api.openai.com/v1/chat/completions"); model=os.getenv("CAMPUS_CHAT_MODEL","gpt-4o-mini")
    if key:
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response=await client.post(endpoint,headers={"Authorization":f"Bearer {key}"},json={"model":model,"messages":[{"role":"system","content":"You are CampusConnect's ABES clubs guide. Answer from the supplied official club profile snapshots only. Do not invent current leaders, dates, benefits, or events; state when the source may be stale and link the official profile. Keep advice helpful and concise."},{"role":"user","content":f"Official club knowledge JSON:\n{json.dumps(catalog,ensure_ascii=False)}\n\nStudent question: {question}"}],"temperature":0.2})
            response.raise_for_status(); answer=response.json()["choices"][0]["message"]["content"]
            return {"answer":answer,"mode":"ai-grounded"}
        except Exception:
            pass
    terms=set(re.findall(r"[a-z0-9]+",question.lower()))
    matched=[]
    for item in catalog:
        searchable=" ".join([item["club"],item["category"],item["about"]," ".join(item["events"])," ".join(item["skills"])]).lower()
        score=sum(1 for word in terms if len(word)>2 and word in searchable)
        if score: matched.append((score,item))
    matched.sort(key=lambda x:x[0],reverse=True)
    if not matched:
        names=", ".join(item["club"] for item in catalog)
        answer=f"I can help compare clubs, events, skills and recruitment. ABES profiles currently listed here include {names}. Ask about one club or interest, like coding, dance, photography or volunteering."
    else:
        item=matched[0][1]
        answer=f"{item['club']} — {item['about']}\n\nSkills: {', '.join(item['skills'])}.\n\nEvents listed on the official profile: {', '.join(item['events']) or 'No event names listed'}.\n\nRecruitment: {item['recruitment']}\n\nOfficial profile: {item['official_page']}\n\nThis is based on the club's published page; confirm current dates and availability with the club."
    return {"answer":answer,"mode":"club-knowledge"}
