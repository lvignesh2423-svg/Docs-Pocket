from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import uuid

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max file size
app.config['PERMANENT_SESSION_LIFETIME'] = 7 * 24 * 3600  # 7 days

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ============ ALLOWED FILE EXTENSIONS ============
ALLOWED_EXTENSIONS = {
    # Documents
    'pdf', 'doc', 'docx', 'txt', 'rtf', 'odt', 'md',
    # Spreadsheets
    'xls', 'xlsx', 'ods', 'csv',
    # Presentations
    'ppt', 'pptx', 'odp',
    # Code files
    'c', 'cpp', 'py', 'java', 'js', 'html', 'css', 'php', 'rb', 'go', 'rs', 'swift', 'kt',
    # Images (for thumbnails)
    'jpg', 'jpeg', 'png', 'gif', 'svg', 'webp',
    # Archives
    'zip', 'rar', '7z', 'tar', 'gz',
    # Other
    'json', 'xml', 'yaml', 'yml', 'sql'
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_file_icon(filename):
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
    icons = {
        'pdf': '📄',
        'doc': '📝', 'docx': '📝',
        'xls': '📊', 'xlsx': '📊', 'csv': '📊',
        'ppt': '📽️', 'pptx': '📽️',
        'py': '🐍', 'java': '☕', 'js': '🟨', 'html': '🌐', 'css': '🎨',
        'c': '⚙️', 'cpp': '⚙️',
        'jpg': '🖼️', 'jpeg': '🖼️', 'png': '🖼️', 'gif': '🖼️',
        'zip': '📦', 'rar': '📦',
        'txt': '📃',
        'json': '🔧'
    }
    return icons.get(ext, '📁')

# ============ DATABASE MODELS ============

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    documents = db.relationship('Document', backref='author', lazy=True, cascade='all, delete-orphan')

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    doc_name = db.Column(db.String(200), nullable=False)
    doc_purpose = db.Column(db.String(100), nullable=False)
    original_filename = db.Column(db.String(300), nullable=False)
    stored_filename = db.Column(db.String(300), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer, default=0)
    file_type = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

def save_file(file):
    original_filename = secure_filename(file.filename)
    unique_id = str(uuid.uuid4())[:8]
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    new_filename = f"{timestamp}_{unique_id}_{original_filename}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], new_filename)
    file.save(filepath)
    file_size = os.path.getsize(filepath)
    return new_filename, filepath, file_size

# ============ USER AUTHENTICATION ============

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        if password != confirm_password:
            flash('Passwords do not match!', 'error')
            return redirect(url_for('register'))
        
        if len(password) < 4:
            flash('Password must be at least 4 characters!', 'error')
            return redirect(url_for('register'))
        
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))
        
        hashed_password = generate_password_hash(password)
        new_user = User(username=username, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash(f'Welcome back, {username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password!', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

# ============ DASHBOARD ============

@app.route('/dashboard')
@login_required
def dashboard():
    recent_docs = Document.query.filter_by(user_id=current_user.id).order_by(Document.created_at.desc()).limit(6).all()
    
    # Get all unique doc_purposes for categorization
    purposes = db.session.query(Document.doc_purpose).filter_by(user_id=current_user.id).distinct().all()
    purposes = [p[0] for p in purposes]
    
    # Group documents by purpose
    docs_by_purpose = {}
    for purpose in purposes:
        docs_by_purpose[purpose] = Document.query.filter_by(user_id=current_user.id, doc_purpose=purpose).order_by(Document.created_at.desc()).all()
    
    total_docs = Document.query.filter_by(user_id=current_user.id).count()
    
    # Get file type statistics
    file_types = db.session.query(Document.file_type).filter_by(user_id=current_user.id).all()
    type_counts = {}
    for ft in file_types:
        type_counts[ft[0]] = type_counts.get(ft[0], 0) + 1
    
    return render_template('dashboard.html', recent_docs=recent_docs, docs_by_purpose=docs_by_purpose, 
                          total_docs=total_docs, type_counts=type_counts)

# ============ DOCUMENT MANAGEMENT ============

@app.route('/add_document', methods=['GET', 'POST'])
@login_required
def add_document():
    if request.method == 'POST':
        doc_name = request.form['doc_name']
        doc_purpose = request.form['doc_purpose']
        file = request.files.get('file')
        
        if not all([doc_name, doc_purpose, file]):
            flash('All fields are required!', 'error')
            return redirect(url_for('add_document'))
        
        if not allowed_file(file.filename):
            flash(f'File type not allowed! Allowed types: {", ".join(sorted(ALLOWED_EXTENSIONS))}', 'error')
            return redirect(url_for('add_document'))
        
        stored_filename, filepath, file_size = save_file(file)
        file_type = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else 'unknown'
        
        new_doc = Document(
            user_id=current_user.id,
            doc_name=doc_name,
            doc_purpose=doc_purpose,
            original_filename=file.filename,
            stored_filename=stored_filename,
            file_path=filepath,
            file_size=file_size,
            file_type=file_type
        )
        
        db.session.add(new_doc)
        db.session.commit()
        
        flash(f'Document "{doc_name}" uploaded successfully!', 'success')
        return redirect(url_for('documents_list'))
    
    return render_template('add_document.html')

@app.route('/documents')
@login_required
def documents_list():
    # Get filter parameter
    purpose_filter = request.args.get('purpose', '')
    
    if purpose_filter:
        documents = Document.query.filter_by(user_id=current_user.id, doc_purpose=purpose_filter).order_by(Document.created_at.desc()).all()
        current_purpose = purpose_filter
    else:
        documents = Document.query.filter_by(user_id=current_user.id).order_by(Document.created_at.desc()).all()
        current_purpose = None
    
    # Get all unique purposes for filter
    purposes = db.session.query(Document.doc_purpose).filter_by(user_id=current_user.id).distinct().all()
    purposes = [p[0] for p in purposes]
    
    return render_template('documents_list.html', documents=documents, purposes=purposes, current_purpose=current_purpose)

@app.route('/view_document/<int:doc_id>')
@login_required
def view_document(doc_id):
    doc = Document.query.get_or_404(doc_id)
    if doc.user_id != current_user.id:
        flash('Access denied!', 'error')
        return redirect(url_for('documents_list'))
    return send_from_directory(app.config['UPLOAD_FOLDER'], doc.stored_filename, as_attachment=False)

@app.route('/download_document/<int:doc_id>')
@login_required
def download_document(doc_id):
    doc = Document.query.get_or_404(doc_id)
    if doc.user_id != current_user.id:
        flash('Access denied!', 'error')
        return redirect(url_for('documents_list'))
    return send_from_directory(app.config['UPLOAD_FOLDER'], doc.stored_filename, as_attachment=True, download_name=doc.original_filename)

@app.route('/delete_document/<int:doc_id>')
@login_required
def delete_document(doc_id):
    doc = Document.query.get_or_404(doc_id)
    if doc.user_id != current_user.id:
        flash('Access denied!', 'error')
        return redirect(url_for('documents_list'))
    
    # Delete the actual file
    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)
    
    db.session.delete(doc)
    db.session.commit()
    flash('Document deleted successfully!', 'success')
    return redirect(url_for('documents_list'))

# ============ CREATE DATABASE ============

with app.app_context():
    db.create_all()
    print("✅ Database created successfully!")

# ============ RUN APP ============

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)