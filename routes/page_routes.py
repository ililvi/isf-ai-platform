from flask import Blueprint, render_template, session, redirect, url_for

bp = Blueprint("pages", __name__)

@bp.route("/")
def index():
    if not session.get('user_id'):
        return redirect(url_for('pages.login_page'))
    return render_template("index.html")


@bp.route('/login.html')
@bp.route('/login')
def login_page():
    if session.get('user_id'):
        return redirect(url_for('pages.index'))
    return render_template('login.html')


@bp.route('/signup.html')
@bp.route('/signup')
def signup_page():
    return render_template('signup.html')


@bp.route('/profile.html')
@bp.route('/profile')
def profile_page():
    if not session.get('user_id'):
        return redirect(url_for('pages.login_page'))
    return render_template('profile.html')

