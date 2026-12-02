from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import os
import shutil
import uuid

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, DateTime, ForeignKey,
    UniqueConstraint, func
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

# ---------------- Configuration ----------------
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
IMAGE_DIR = UPLOAD_DIR / "images"
VIDEO_DIR = UPLOAD_DIR / "videos"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = f"sqlite:///{(BASE_DIR / 'social_network.db').as_posix()}"
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE_THIS_SECRET_KEY_BEFORE_DEPLOYING")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
MAX_UPLOAD_SIZE = 100 * 1024 * 1024  # 100 MB

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

app = FastAPI(title="Social Network API", version="1.0.0")

# For local frontend development. Restrict this list to your real frontend domain in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


# ---------------- Database models ----------------
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(40), unique=True, index=True, nullable=False)
    full_name = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)
    bio = Column(String(300), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    posts = relationship("Post", back_populates="owner", cascade="all, delete-orphan")


class Post(Base):
    __tablename__ = "posts"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    caption = Column(Text, default="")
    media_url = Column(String(500), nullable=True)
    media_type = Column(String(20), nullable=True)  # image or video
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    owner = relationship("User", back_populates="posts")
    likes = relationship("Like", cascade="all, delete-orphan")
    comments = relationship("Comment", cascade="all, delete-orphan")
    shares = relationship("Share", cascade="all, delete-orphan")


class Like(Base):
    __tablename__ = "likes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="uq_user_post_like"),)


class Comment(Base):
    __tablename__ = "comments"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Share(Base):
    __tablename__ = "shares"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)


# ---------------- Pydantic schemas ----------------
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    full_name: str
    bio: str
    created_at: datetime


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=300)


class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


# ---------------- Helpers ----------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)


def create_access_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired login token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise credentials_error
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_error
    return user


def post_to_dict(post: Post, current_user_id: Optional[int] = None):
    return {
        "id": post.id,
        "user": {
            "id": post.owner.id,
            "username": post.owner.username,
            "full_name": post.owner.full_name,
        },
        "caption": post.caption,
        "media_url": post.media_url,
        "media_type": post.media_type,
        "created_at": post.created_at,
        "likes_count": len(post.likes),
        "comments_count": len(post.comments),
        "shares_count": len(post.shares),
        "liked_by_me": any(x.user_id == current_user_id for x in post.likes) if current_user_id else False,
    }


def save_upload(upload: UploadFile, folder: Path, allowed_types: set[str], media_type: str):
    if upload.content_type not in allowed_types:
        raise HTTPException(400, f"Unsupported {media_type} file type")
    suffix = Path(upload.filename or "").suffix.lower()
    allowed_suffixes = {".jpg", ".jpeg", ".png", ".webp"} if media_type == "image" else {".mp4", ".mov", ".webm"}
    if suffix not in allowed_suffixes:
        raise HTTPException(400, f"Unsupported {media_type} file extension")

    filename = f"{uuid.uuid4().hex}{suffix}"
    destination = folder / filename
    size = 0
    try:
        with destination.open("wb") as out:
            while chunk := upload.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_SIZE:
                    raise HTTPException(413, "File is larger than 100 MB")
                out.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return filename


# ---------------- Basic routes ----------------
@app.get("/")
def home():
    return {"message": "Social Network API is running", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------- Authentication ----------------
@app.post("/auth/register", response_model=UserOut, status_code=201)
def register(data: UserCreate, db: Session = Depends(get_db)):
    username = data.username.lower()
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(409, "This username is already registered")
    user = User(
        username=username,
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/auth/login")
def login(username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username.lower()).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password")
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username, "full_name": user.full_name},
    }


@app.get("/auth/me", response_model=UserOut)
def my_account(current_user: User = Depends(get_current_user)):
    return current_user


# ---------------- Profiles ----------------
@app.patch("/users/me", response_model=UserOut)
def update_profile(
    data: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.full_name is not None:
        current_user.full_name = data.full_name.strip()
    if data.bio is not None:
        current_user.bio = data.bio
    db.commit()
    db.refresh(current_user)
    return current_user


@app.get("/users/{username}")
def get_profile(username: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username.lower()).first()
    if not user:
        raise HTTPException(404, "User not found")
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "bio": user.bio,
        "posts_count": db.query(Post).filter(Post.user_id == user.id).count(),
    }


# ---------------- Posts and media ----------------
@app.post("/posts", status_code=201)
def create_post(
    caption: str = Form(""),
    image: Optional[UploadFile] = File(None),
    video: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(caption) > 5000:
        raise HTTPException(400, "Caption is too long")
    if image and video:
        raise HTTPException(400, "Upload either an image or a video, not both")

    media_url = None
    media_type = None
    if image:
        filename = save_upload(
            image, IMAGE_DIR,
            {"image/jpeg", "image/png", "image/webp"},
            "image"
        )
        media_url = f"/uploads/images/{filename}"
        media_type = "image"
    elif video:
        filename = save_upload(
            video, VIDEO_DIR,
            {"video/mp4", "video/quicktime", "video/webm"},
            "video"
        )
        media_url = f"/uploads/videos/{filename}"
        media_type = "video"

    post = Post(user_id=current_user.id, caption=caption.strip(), media_url=media_url, media_type=media_type)
    db.add(post)
    db.commit()
    db.refresh(post)
    return post_to_dict(post, current_user.id)


@app.get("/posts")
def list_posts(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(lambda: None),
):
    # Public feed. Use /feed when you need liked_by_me for the logged-in user.
    limit = max(1, min(limit, 100))
    posts = db.query(Post).order_by(Post.created_at.desc()).offset(max(0, skip)).limit(limit).all()
    return [post_to_dict(p) for p in posts]


@app.get("/feed")
def personalized_feed(
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    posts = db.query(Post).order_by(Post.created_at.desc()).offset(max(0, skip)).limit(limit).all()
    return [post_to_dict(p, current_user.id) for p in posts]


@app.get("/posts/{post_id}")
def get_post(post_id: int, db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    return post_to_dict(post)


@app.delete("/posts/{post_id}")
def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    if post.user_id != current_user.id:
        raise HTTPException(403, "You can delete only your own posts")
    if post.media_url:
        file_path = BASE_DIR / post.media_url.lstrip("/")
        file_path.unlink(missing_ok=True)
    db.delete(post)
    db.commit()
    return {"message": "Post deleted successfully"}


# ---------------- Likes ----------------
@app.post("/posts/{post_id}/like")
def like_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    existing = db.query(Like).filter_by(user_id=current_user.id, post_id=post_id).first()
    if existing:
        return {"message": "You already liked this post", "liked": True}
    db.add(Like(user_id=current_user.id, post_id=post_id))
    db.commit()
    return {"message": "Post liked", "liked": True}


@app.delete("/posts/{post_id}/like")
def unlike_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    like = db.query(Like).filter_by(user_id=current_user.id, post_id=post_id).first()
    if not like:
        raise HTTPException(404, "Like not found")
    db.delete(like)
    db.commit()
    return {"message": "Like removed", "liked": False}


# ---------------- Comments ----------------
@app.post("/posts/{post_id}/comments", status_code=201)
def add_comment(
    post_id: int,
    data: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not db.query(Post).filter(Post.id == post_id).first():
        raise HTTPException(404, "Post not found")
    comment = Comment(user_id=current_user.id, post_id=post_id, text=data.text.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {
        "id": comment.id,
        "post_id": post_id,
        "user": {"id": current_user.id, "username": current_user.username},
        "text": comment.text,
        "created_at": comment.created_at,
    }


@app.get("/posts/{post_id}/comments")
def list_comments(post_id: int, db: Session = Depends(get_db)):
    if not db.query(Post).filter(Post.id == post_id).first():
        raise HTTPException(404, "Post not found")
    comments = db.query(Comment).filter(Comment.post_id == post_id).order_by(Comment.created_at.asc()).all()
    result = []
    for c in comments:
        user = db.query(User).filter(User.id == c.user_id).first()
        result.append({
            "id": c.id,
            "user": {"id": user.id, "username": user.username, "full_name": user.full_name},
            "text": c.text,
            "created_at": c.created_at,
        })
    return result


@app.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "Comment not found")
    post = db.query(Post).filter(Post.id == comment.post_id).first()
    if comment.user_id != current_user.id and (not post or post.user_id != current_user.id):
        raise HTTPException(403, "You cannot delete this comment")
    db.delete(comment)
    db.commit()
    return {"message": "Comment deleted"}


# ---------------- Shares ----------------
@app.post("/posts/{post_id}/share", status_code=201)
def share_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    share = Share(user_id=current_user.id, post_id=post_id)
    db.add(share)
    db.commit()
    db.refresh(share)
    return {"message": "Post shared", "share_id": share.id, "post_id": post_id}


@app.get("/users/{username}/posts")
def user_posts(username: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username.lower()).first()
    if not user:
        raise HTTPException(404, "User not found")
    posts = db.query(Post).filter(Post.user_id == user.id).order_by(Post.created_at.desc()).all()
    return [post_to_dict(p) for p in posts]
