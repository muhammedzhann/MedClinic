import hmac
import re
import secrets
import unicodedata
from datetime import date, datetime

import pymysql
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import CLINIC_TIMEZONE, DB_CONFIG, DB_NAME, DEMO_BOOKING_TIME, SECRET_KEY, WEB_PORT

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

GENDERS = ('Ер', 'Әйел')
SPECIALTIES = ('Терапевт', 'Кардиолог', 'Невропатолог', 'Стоматолог',
               'Хирург', 'Педиатр', 'Офтальмолог', 'Дерматолог')
STATUSES = ('Жазылды', 'Қабылданды')
MAX_DB_INT = 2147483647
SEARCH_LIMIT = 100
SLOTS = tuple(f'{hour:02}:{minute:02}' for hour in range(9, 18) for minute in (0, 30))
PUBLIC_PAGES = {'login', 'register'}
PATIENT_PAGES = {
    'index', 'doctors', 'logout', 'self_booking', 'my_appointments',
    'profile', 'profile_edit', 'clinic_about', 'featured_doctors',
}
ADMIN_EMAIL = 'admin@medclinic.test'
PASSWORD_HASH_METHOD = 'pbkdf2:sha256:600000'
SLOT_TAKEN = 'Бұл уақытта дәрігерге қабылдау жазылған. Басқа уақытты таңдаңыз.'


def clinic_now():
    return datetime.now(CLINIC_TIMEZONE)


def patient_booking_now():
    now = clinic_now()
    if DEMO_BOOKING_TIME:
        return datetime.combine(now.date(), DEMO_BOOKING_TIME, CLINIC_TIMEZONE)
    return now


# Әр сұраныс деректер қорымен бір қосылымды пайдаланады.
def db():
    if 'db' not in g:
        g.db = pymysql.connect(database=DB_NAME, cursorclass=pymysql.cursors.DictCursor,
                               **DB_CONFIG)
    return g.db


@app.teardown_appcontext
def close_db(error):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()


def query(sql, params=(), one=False):
    with db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone() if one else cursor.fetchall()


def write(sql, params):
    connection = db()
    try:
        with connection.cursor() as cursor:
            count = cursor.execute(sql, params)
        connection.commit()
        return count
    except pymysql.MySQLError:
        connection.rollback()
        raise


def required_row(sql, row_id):
    if not 1 <= row_id <= MAX_DB_INT:
        abort(404)
    row = query(sql, (row_id,), one=True)
    if row is None:
        abort(404)
    return row


# Авторизация және барлық POST формаларының CSRF қорғанысы.
@app.before_request
def protect():
    if request.endpoint is None or request.endpoint == 'static':
        return
    role = session.get('role')
    if request.endpoint not in PUBLIC_PAGES and (
        'user_id' not in session or role not in ('admin', 'patient')
    ):
        return redirect(url_for('login'))
    if role == 'patient' and request.endpoint not in PUBLIC_PAGES | PATIENT_PAGES:
        abort(403)
    token = session.setdefault('csrf_token', secrets.token_hex(32))
    if request.method == 'POST':
        supplied = request.form.get('csrf_token', '')
        if not supplied.isascii() or not secrets.compare_digest(token, supplied):
            abort(400)


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(405)
def http_error(error):
    messages = {
        400: 'Сұранысты тексеру сәтсіз аяқталды. Бетті қайта ашып көріңіз.',
        403: 'Бұл бетке кіруге рұқсат жоқ.',
        404: 'Сұралған бет немесе жазба табылмады.',
        405: 'Бұл әрекетке осы сұраныс әдісі арқылы рұқсат берілмейді.',
    }
    return render_template('base.html', error=messages[error.code]), error.code


@app.errorhandler(pymysql.MySQLError)
def database_error(error):
    app.logger.error('Деректер қоры қатесінің коды: %s', error.args[0])
    return render_template('base.html', error='Деректер қорымен жұмыс істеу мүмкін болмады. '
                           'MariaDB серверін және қосылу параметрлерін тексеріңіз.'), 503


@app.template_filter()
def clock(value):
    hours, remainder = divmod(int(value.total_seconds()), 3600)
    return f'{hours:02}:{remainder // 60:02}'


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('role'):
        return redirect(url_for('index'))
    email = ''
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        if not valid_email(email) or not 6 <= len(password) <= 255:
            flash('Email енгізіңіз. Құпиясөз 6–255 таңбадан тұруы керек.', 'error')
        else:
            role = 'admin' if email == ADMIN_EMAIL else 'patient'
            if role == 'admin':
                user = query('SELECT id, password FROM users WHERE username = %s', ('admin',), one=True)
            else:
                user = query('SELECT patient_id AS id, password FROM patient_accounts WHERE email = %s',
                             (email,), one=True)
            stored = user['password'] if user else ''
            legacy_admin = role == 'admin' and user and not stored.startswith(('scrypt:', 'pbkdf2:'))
            if legacy_admin:
                valid_password = hmac.compare_digest(stored.encode(), password.encode())
                if valid_password:
                    write('UPDATE users SET password = %s WHERE id = %s AND password = %s',
                          (generate_password_hash(password, method=PASSWORD_HASH_METHOD), user['id'], stored))
            else:
                valid_password = user and check_password_hash(stored, password)
            if valid_password:
                session.clear()
                session.update(user_id=user['id'], role=role)
                return redirect(url_for('index'))
            flash('Email немесе құпиясөз қате.', 'error')
    return render_template('login.html', email=email)


@app.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.get('/')
def index(**dialog):
    if session.get('role') == 'patient':
        return render_template('patient_home.html', specialties=SPECIALTIES, rows=featured_doctor_rows(),
                               first_slot=SLOTS[0], last_slot=SLOTS[-1], **dialog)
    today = clinic_now().date()
    counts = query("""
        SELECT (SELECT COUNT(*) FROM patients) AS patients,
               (SELECT COUNT(*) FROM doctors) AS doctors,
               (SELECT COUNT(*) FROM appointments) AS appointments,
               (SELECT COUNT(*) FROM appointments WHERE appointment_date = %s) AS today
    """, (today,), one=True)
    rows = query('SELECT * FROM appointment_details WHERE appointment_date = %s '
                 'ORDER BY appointment_time, id', (today,))
    return render_template('index.html', counts=counts, today=today, rows=rows, **dialog)


@app.get('/about')
def clinic_about():
    return render_template('clinic_about.html', first_slot=SLOTS[0], last_slot=SLOTS[-1])


@app.get('/featured-doctors')
def featured_doctors():
    return render_template('featured_doctors.html', rows=featured_doctor_rows())


def featured_doctor_rows():
    return query('SELECT id, full_name, specialty, room, experience, education FROM doctors '
                 'WHERE experience IS NOT NULL ORDER BY experience DESC, id LIMIT 6')


def search_pattern(value):
    if len(value) > SEARCH_LIMIT:
        flash(f'Іздеу мәтіні {SEARCH_LIMIT} таңбадан аспауы керек.', 'error')
        return None
    # LIKE ішінде пайдаланушы енгізген %, _ және ! таңбаларын жай мәтін деп қарау.
    return '%' + value.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'


def list_url(kind):
    keys = ('day', 'doctor_id', 'status') if kind == 'appointments' else ('q',)
    return url_for(kind, **{key: request.args[key] for key in keys if key in request.args})


@app.get('/patients')
def patients(**dialog):
    term = request.args.get('q', '').strip()
    pattern = search_pattern(term)
    rows = query("SELECT * FROM patients WHERE full_name LIKE %s ESCAPE '!' "
                 "OR iin LIKE %s ESCAPE '!' ORDER BY id", (pattern, pattern)) if pattern is not None else []
    return render_template('patients.html', rows=rows, term=term, **dialog)


def fields(*names):
    return {name: request.form.get(name, '').strip() for name in names}


def parse_date(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        return None
    try:
        day = date.fromisoformat(value)
        return day if day.year >= 1000 else None
    except ValueError:
        return None


def full_name_error(name):
    if not 1 <= len(name) <= 100:
        return 'Аты-жөнін енгізіңіз. Ең көбі 100 таңба.'
    words = unicodedata.normalize('NFC', name).split(' ')
    if not all(word and word[0].isalpha() and all(
        char.isalpha() or unicodedata.category(char).startswith('M') for char in word
    ) for word in words):
        return 'Аты-жөніне тек әріп жазыңыз. Сөздерді бос орынмен бөліңіз.'
    return None


@app.template_filter()
def phone_display(phone):
    digits = re.sub(r'[+ ()-]', '', phone or '')
    if re.fullmatch(r'[78][0-9]{10}', digits):
        return f'+7 {digits[1:4]} {digits[4:7]} {digits[7:]}'
    return phone or '+7'


def valid_phone(phone):
    return bool(re.fullmatch(r'\+7 [0-9]{3} [0-9]{3} [0-9]{4}', phone))


PHONE_ERROR = 'Телефон нөмірін +7 778 078 4151 пішімінде енгізіңіз.'


def valid_email(email):
    return len(email) <= 254 and bool(re.fullmatch(
        r"[a-z0-9.!#$%&'*+/=?^`{|}~_-]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
        r"(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", email
    ))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('role'):
        return redirect(url_for('index'))
    patient = {}
    errors = {}
    today = clinic_now().date()
    if request.method == 'POST':
        patient = fields('full_name', 'iin', 'birth_date', 'gender', 'phone', 'email')
        email = patient['email'].lower()
        password = request.form.get('password', '')
        birth = parse_date(patient['birth_date'])
        phone = patient['phone']
        name_error = full_name_error(patient['full_name'])
        if name_error:
            errors['full_name'] = name_error
        if not re.fullmatch(r'[0-9]{12}', patient['iin']):
            errors['iin'] = 'ЖСН дәл 12 цифрдан тұруы керек.'
        if birth is None or birth > today:
            errors['birth_date'] = 'Туған күнді дұрыс енгізіңіз.'
        if patient['gender'] not in GENDERS:
            errors['gender'] = 'Жынысын таңдаңыз.'
        if not valid_phone(phone):
            errors['phone'] = PHONE_ERROR
        if not valid_email(email):
            errors['email'] = 'Email мекенжайын дұрыс енгізіңіз.'
        elif email == ADMIN_EMAIL:
            errors['email'] = 'Бұл email тіркелген.'
        if not 6 <= len(password) <= 255:
            errors['password'] = 'Құпиясөз 6–255 таңбадан тұруы керек.'
        if not errors:
            password_hash = generate_password_hash(password, method=PASSWORD_HASH_METHOD)
            connection = db()
            duplicate_field = 'iin'
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        'INSERT INTO patients (full_name, iin, birth_date, gender, phone) '
                        'VALUES (%s, %s, %s, %s, %s)',
                        (patient['full_name'], patient['iin'], birth, patient['gender'], phone),
                    )
                    patient_id = cursor.lastrowid
                    duplicate_field = 'email'
                    cursor.execute('INSERT INTO patient_accounts (patient_id, email, password) '
                                   'VALUES (%s, %s, %s)', (patient_id, email, password_hash))
                connection.commit()
            except pymysql.MySQLError as error:
                connection.rollback()
                if not isinstance(error, pymysql.IntegrityError) or error.args[0] != 1062:
                    raise
                errors[duplicate_field] = (
                    'Бұл email тіркелген.' if duplicate_field == 'email'
                    else 'Бұл ЖСН тіркелген. Клиника тіркеушісіне хабарласыңыз.'
                )
            else:
                flash('Тіркелу аяқталды. Email мен құпиясөзді енгізіп кіріңіз.', 'success')
                return redirect(url_for('login'))
    return render_template('register.html', patient=patient, genders=GENDERS, today=today,
                           field_errors=errors)


# Бір форма пациентті қосуға да, өңдеуге де қолданылады.
@app.route('/patients/add', methods=['GET', 'POST'])
@app.route('/patients/<int:row_id>/edit', methods=['GET', 'POST'])
def patient_form(row_id=None):
    patient = {} if row_id is None else required_row('SELECT * FROM patients WHERE id = %s', row_id)
    if patient.get('phone'):
        patient['phone'] = phone_display(patient['phone'])
    today = clinic_now().date()
    field_errors = {}
    if request.method == 'POST':
        patient = fields('full_name', 'iin', 'birth_date', 'gender', 'phone', 'address')
        birth = parse_date(patient['birth_date'])
        errors = []
        name_error = full_name_error(patient['full_name'])
        if name_error:
            field_errors['full_name'] = name_error
        if not re.fullmatch(r'[0-9]{12}', patient['iin']):
            field_errors['iin'] = 'ЖСН дәл 12 цифрдан тұруы керек.'
        if birth is None or birth > today:
            errors.append('Туған күнді дұрыс енгізіңіз. Туған күн болашақта болмауы керек.')
        if patient['gender'] not in GENDERS:
            errors.append('Жынысын таңдаңыз.')
        phone = patient['phone']
        if not valid_phone(phone):
            field_errors['phone'] = PHONE_ERROR
        if len(patient['address']) > 200:
            errors.append('Мекенжай 200 таңбадан аспауы керек.')
        for error in errors:
            flash(error, 'error')
        if not errors and not field_errors:
            params = (patient['full_name'], patient['iin'], birth, patient['gender'],
                      phone, patient['address'] or None)
            try:
                if row_id is None:
                    connection = db()
                    try:
                        with connection.cursor() as cursor:
                            cursor.callproc('AddPatient', params)
                            while cursor.nextset():
                                pass
                        connection.commit()
                    except pymysql.MySQLError:
                        connection.rollback()
                        raise
                else:
                    write('UPDATE patients SET full_name=%s, iin=%s, birth_date=%s, gender=%s, '
                          'phone=%s, address=%s WHERE id=%s', (*params, row_id))
            except pymysql.IntegrityError as error:
                if error.args[0] != 1062:
                    raise
                field_errors['iin'] = 'Бұл ЖСН бұрын тіркелген.'
            else:
                flash('Пациент сақталды.', 'success')
                return redirect(list_url('patients'))
    title = 'Пациентті өңдеу' if row_id is not None else 'Пациент қосу'
    return patients(form_dialog={'title': title, 'patient': patient, 'genders': GENDERS,
                                 'today': today, 'field_errors': field_errors, 'back_url': list_url('patients')})


@app.get('/patients/<int:row_id>/history')
def patient_history(row_id):
    patient = required_row('SELECT * FROM patients WHERE id = %s', row_id)
    with db().cursor() as cursor:
        cursor.callproc('GetPatientAppointments', (row_id,))
        rows = cursor.fetchall()
        while cursor.nextset():
            pass
    return render_template('patient_history.html', patient=patient, rows=rows)


@app.get('/doctors')
def doctors(**dialog):
    term = request.args.get('q', '').strip()
    pattern = search_pattern(term)
    rows = query("""
        SELECT d.id, d.full_name, d.specialty, d.room, d.phone, d.experience,
               COUNT(a.id) AS appointment_count
        FROM doctors AS d
        LEFT JOIN appointments AS a ON a.doctor_id = d.id
        WHERE d.full_name LIKE %s ESCAPE '!' OR d.specialty LIKE %s ESCAPE '!'
        GROUP BY d.id, d.full_name, d.specialty, d.room, d.phone, d.experience
        ORDER BY d.id
    """, (pattern, pattern)) if pattern is not None else []
    return render_template('doctors.html', rows=rows, term=term, **dialog)


@app.route('/doctors/add', methods=['GET', 'POST'])
@app.route('/doctors/<int:row_id>/edit', methods=['GET', 'POST'])
def doctor_form(row_id=None):
    doctor = {} if row_id is None else required_row('SELECT * FROM doctors WHERE id = %s', row_id)
    if doctor.get('phone'):
        doctor['phone'] = phone_display(doctor['phone'])
    field_errors = {}
    if request.method == 'POST':
        doctor = fields('full_name', 'specialty', 'room', 'phone', 'experience', 'education')
        experience = doctor['experience']
        errors = []
        name_error = full_name_error(doctor['full_name'])
        if name_error:
            field_errors['full_name'] = name_error
        if doctor['specialty'] not in SPECIALTIES:
            errors.append('Мамандықты таңдаңыз.')
        if not 1 <= len(doctor['room']) <= 10:
            errors.append('Кабинетті енгізіңіз. Ең көбі 10 таңба.')
        phone = doctor['phone']
        if phone not in ('', '+7') and not valid_phone(phone):
            field_errors['phone'] = PHONE_ERROR
        if experience and (not re.fullmatch(r'[0-9]{1,10}', experience)
                             or int(experience) > MAX_DB_INT):
            errors.append('Еңбек өтілін теріс емес бүтін санмен енгізіңіз.')
        if len(doctor['education']) > 255:
            field_errors['education'] = 'Білім туралы ақпарат 255 таңбадан аспауы керек.'
        for error in errors:
            flash(error, 'error')
        if not errors and not field_errors:
            params = (doctor['full_name'], doctor['specialty'], doctor['room'],
                      None if phone in ('', '+7') else phone, int(experience) if experience else None,
                      doctor['education'] or None)
            if row_id is None:
                write('INSERT INTO doctors (full_name, specialty, room, phone, experience, education) '
                      'VALUES (%s, %s, %s, %s, %s, %s)', params)
            else:
                write('UPDATE doctors SET full_name=%s, specialty=%s, room=%s, phone=%s, '
                      'experience=%s, education=%s WHERE id=%s', (*params, row_id))
            flash('Дәрігер сақталды.', 'success')
            return redirect(list_url('doctors'))
    title = 'Дәрігерді өңдеу' if row_id is not None else 'Дәрігер қосу'
    return doctors(form_dialog={'title': title, 'doctor': doctor, 'specialties': SPECIALTIES,
                                'field_errors': field_errors, 'back_url': list_url('doctors')})


@app.get('/appointments')
def appointments(**dialog):
    filters = request.args
    conditions = []
    params = []
    choices = query('SELECT id, full_name FROM doctors ORDER BY full_name')
    invalid_filter = False
    if filters.get('day'):
        day = parse_date(filters['day'])
        if day is None:
            flash('Сүзгі күнін дұрыс енгізіңіз.', 'error')
            invalid_filter = True
        else:
            conditions.append('appointment_date = %s')
            params.append(day)
    doctor_id = filters.get('doctor_id', type=int)
    if filters.get('doctor_id'):
        if doctor_id not in {doctor['id'] for doctor in choices}:
            flash('Сүзгі үшін тізімдегі дәрігерді таңдаңыз.', 'error')
            invalid_filter = True
        else:
            conditions.append('doctor_id = %s')
            params.append(doctor_id)
    if filters.get('status'):
        if filters['status'] not in STATUSES:
            flash('Сүзгі мәртебесін дұрыс таңдаңыз.', 'error')
            invalid_filter = True
        else:
            conditions.append('status = %s')
            params.append(filters['status'])
    sql = 'SELECT * FROM appointment_details'
    if conditions:
        sql += ' WHERE ' + ' AND '.join(conditions)
    rows = [] if invalid_filter else query(
        sql + ' ORDER BY appointment_date DESC, appointment_time, id', params
    )
    return render_template('appointments.html', rows=rows, doctors=choices, statuses=STATUSES,
                           selected_doctor=doctor_id, filters=filters, **dialog)


# Дәрігер жолы тексеру мен INSERT аяқталғанша құлыпталады.
def book_appointment(patient_id, doctor_id, day, time, reason, *, today_only=False):
    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute('START TRANSACTION')
            cursor.execute('SELECT id FROM doctors WHERE id = %s FOR UPDATE', (doctor_id,))
            if not cursor.fetchone():
                raise ValueError('Таңдалған дәрігер табылмады.')
            cursor.execute('SELECT id FROM appointments WHERE doctor_id = %s '
                           'AND appointment_date = %s AND appointment_time = %s',
                           (doctor_id, day, time))
            if cursor.fetchone():
                raise ValueError(SLOT_TAKEN)
            cursor.execute('SELECT id FROM patients WHERE id = %s', (patient_id,))
            if not cursor.fetchone():
                raise ValueError('Таңдалған пациент табылмады.')
            now = patient_booking_now() if today_only else clinic_now()
            if today_only and day != now.date():
                raise ValueError('Талонға тек бүгінгі күнге жазылуға болады.')
            if datetime.combine(day, datetime.strptime(time, '%H:%M').time(),
                                CLINIC_TIMEZONE) <= now:
                raise ValueError('Өткен уақытқа қабылдау жазуға болмайды.')
            cursor.execute('INSERT INTO appointments '
                           '(patient_id, doctor_id, appointment_date, appointment_time, reason, status) '
                           'VALUES (%s, %s, %s, %s, %s, %s)',
                           (patient_id, doctor_id, day, time, reason, STATUSES[0]))
        connection.commit()
    except (ValueError, pymysql.MySQLError):
        connection.rollback()
        raise


@app.route('/doctors/<int:row_id>/book', methods=['GET', 'POST'])
def self_booking(row_id):
    if session.get('role') != 'patient':
        abort(403)
    doctor = required_row('SELECT id, full_name, specialty, room FROM doctors WHERE id = %s', row_id)
    now = patient_booking_now()
    today = now.date()
    form = fields('day', 'time', 'reason') if request.method == 'POST' else {}
    if request.method == 'POST':
        if form['day'] != today.isoformat():
            flash('Талонға тек бүгінгі күнге жазылуға болады.', 'error')
        elif form['time'] not in SLOTS:
            flash('Тізімнен қабылдау уақытын таңдаңыз.', 'error')
        elif len(form['reason']) > 255:
            flash('Қабылдау себебі 255 таңбадан аспауы керек.', 'error')
        else:
            try:
                book_appointment(session['user_id'], row_id, today, form['time'],
                                 form['reason'] or None, today_only=True)
            except ValueError as error:
                flash(str(error), 'error')
            except pymysql.IntegrityError as error:
                if error.args[0] != 1062:
                    raise
                flash(SLOT_TAKEN, 'error')
            else:
                flash('Қабылдау жазылды.', 'success')
                return redirect(url_for('my_appointments'))
    occupied = {clock(row['appointment_time']) for row in query(
        'SELECT appointment_time FROM appointments WHERE doctor_id = %s AND appointment_date = %s',
        (row_id, today),
    )}
    slots = [slot for slot in SLOTS if slot not in occupied and slot > now.strftime('%H:%M')]
    from_home = request.args.get('source') == 'home'
    back_url = url_for('index', _anchor='featured-doctors') if from_home else list_url('doctors')
    form_dialog = {
        'title': 'Қабылдауға жазылу', 'booking': True, 'doctor': doctor, 'day': today,
        'slots': slots, 'form': form, 'demo_time': DEMO_BOOKING_TIME, 'back_url': back_url,
    }
    show_page = index if from_home else doctors
    return show_page(form_dialog=form_dialog)


@app.get('/my-appointments')
def my_appointments():
    if session.get('role') != 'patient':
        abort(403)
    rows = query('SELECT * FROM appointment_details WHERE patient_id = %s '
                 'ORDER BY appointment_date DESC, appointment_time DESC, id DESC',
                 (session['user_id'],))
    return render_template('my_appointments.html', rows=rows, today=clinic_now().date())


@app.get('/profile', defaults={'editing': False})
@app.route('/profile/edit', methods=['GET', 'POST'], defaults={'editing': True}, endpoint='profile_edit')
def profile(editing):
    if session.get('role') != 'patient':
        abort(403)
    patient = required_row(
        'SELECT p.full_name, a.email, p.birth_date, p.gender, p.phone, p.address '
        'FROM patient_accounts AS a JOIN patients AS p ON p.id = a.patient_id '
        'WHERE a.patient_id = %s',
        session['user_id'],
    )
    errors = {}
    today = clinic_now().date()
    if request.method == 'POST':
        patient = fields('full_name', 'email', 'birth_date', 'gender', 'phone', 'address')
        email = patient['email'].lower()
        birth = parse_date(patient['birth_date'])
        name_error = full_name_error(patient['full_name'])
        if name_error:
            errors['full_name'] = name_error
        if not valid_email(email):
            errors['email'] = 'Email мекенжайын дұрыс енгізіңіз.'
        elif email == ADMIN_EMAIL:
            errors['email'] = 'Бұл email тіркелген.'
        if birth is None or birth > today:
            errors['birth_date'] = 'Туған күнді дұрыс енгізіңіз.'
        if patient['gender'] not in GENDERS:
            errors['gender'] = 'Жынысын таңдаңыз.'
        if not valid_phone(patient['phone']):
            errors['phone'] = PHONE_ERROR
        if len(patient['address']) > 200:
            errors['address'] = 'Мекенжай 200 таңбадан аспауы керек.'
        if not errors:
            try:
                write('UPDATE patients AS p JOIN patient_accounts AS a ON a.patient_id = p.id '
                      'SET p.full_name = %s, a.email = %s, p.birth_date = %s, p.gender = %s, '
                      'p.phone = %s, p.address = %s WHERE p.id = %s',
                      (patient['full_name'], email, birth, patient['gender'], patient['phone'],
                       patient['address'] or None, session['user_id']))
            except pymysql.IntegrityError as error:
                if error.args[0] != 1062:
                    raise
                errors['email'] = 'Бұл email тіркелген.'
            else:
                flash('Профиль сақталды.', 'success')
                return redirect(url_for('profile'))
    if editing and request.method == 'GET':
        patient['phone'] = phone_display(patient['phone'])
    return render_template('profile.html', patient=patient, editing=editing, today=today,
                           genders=GENDERS, field_errors=errors), 200, {'Cache-Control': 'no-store'}


@app.route('/appointments/add', methods=['GET', 'POST'])
def appointment_form():
    from_home = request.args.get('source') == 'home'
    back_url = url_for('index') if from_home else list_url('appointments')
    form = {}
    if request.method == 'POST':
        form = fields('patient_id', 'doctor_id', 'day', 'time', 'reason')
        day = parse_date(form['day'])
        patient_id = request.form.get('patient_id', type=int)
        doctor_id = request.form.get('doctor_id', type=int)
        errors = []
        if patient_id is None or not 1 <= patient_id <= MAX_DB_INT:
            errors.append('Тізімнен пациентті таңдаңыз.')
        if doctor_id is None or not 1 <= doctor_id <= MAX_DB_INT:
            errors.append('Тізімнен дәрігерді таңдаңыз.')
        if day is None:
            errors.append('Қабылдау күнін дұрыс енгізіңіз.')
        if form['time'] not in SLOTS:
            errors.append('Тізімнен қабылдау уақытын таңдаңыз.')
        if len(form['reason']) > 255:
            errors.append('Қабылдау себебі 255 таңбадан аспауы керек.')
        for error in errors:
            flash(error, 'error')
        if not errors:
            try:
                book_appointment(patient_id, doctor_id, day, form['time'], form['reason'] or None)
            except ValueError as error:
                flash(str(error), 'error')
            except pymysql.IntegrityError as error:
                if error.args[0] == 1062:
                    flash(SLOT_TAKEN, 'error')
                elif error.args[0] == 1452:
                    flash('Таңдалған пациент немесе дәрігер табылмады.', 'error')
                else:
                    raise
            else:
                flash('Қабылдау жазылды.', 'success')
                return redirect(back_url)
    form_dialog = {
        'title': 'Қабылдауға жазу',
        'form': form,
        'slots': SLOTS,
        'patients': query('SELECT id, full_name, iin FROM patients ORDER BY full_name'),
        'doctors': query('SELECT id, full_name, specialty FROM doctors ORDER BY full_name'),
        'today': clinic_now().date(),
        'back_url': back_url,
    }
    show_page = index if from_home else appointments
    return show_page(form_dialog=form_dialog)


@app.post('/appointments/<int:row_id>/complete', defaults={'completed': True})
@app.post('/appointments/<int:row_id>/reopen', defaults={'completed': False})
def appointment_status(row_id, completed):
    required_row('SELECT id FROM appointments WHERE id = %s', row_id)
    status = STATUSES[1] if completed else STATUSES[0]
    write('UPDATE appointments SET status = %s WHERE id = %s', (status, row_id))
    flash('Қабылдау мәртебесі жаңартылды.', 'success')
    return redirect(list_url('appointments'))


# GET растау бетін ғана көрсетеді. Жою тек POST арқылы орындалады.
@app.route('/patients/<int:row_id>/delete', methods=['GET', 'POST'], defaults={'kind': 'patients'})
@app.route('/doctors/<int:row_id>/delete', methods=['GET', 'POST'], defaults={'kind': 'doctors'})
@app.route('/appointments/<int:row_id>/delete', methods=['GET', 'POST'],
           defaults={'kind': 'appointments'})
def delete_record(kind, row_id):
    select_sql, delete_sql, show_list, label = {
        'patients': ('SELECT full_name AS name FROM patients WHERE id = %s',
                     'DELETE FROM patients WHERE id = %s', patients, 'Пациентті жою'),
        'doctors': ('SELECT full_name AS name FROM doctors WHERE id = %s',
                    'DELETE FROM doctors WHERE id = %s', doctors, 'Дәрігерді жою'),
        'appointments': (
            "SELECT CONCAT(patient_name, ' / ', doctor_name, ' / ', appointment_date, ' ', "
            "TIME_FORMAT(appointment_time, '%%H:%%i')) AS name FROM appointment_details WHERE id = %s",
            'DELETE FROM appointments WHERE id = %s', appointments, 'Қабылдауды болдырмау'),
    }[kind]
    record = required_row(select_sql, row_id)
    if request.method == 'POST':
        try:
            if not write(delete_sql, (row_id,)):
                abort(404)
        except pymysql.IntegrityError as error:
            if error.args[0] != 1451:
                raise
            flash('Бұл жазбаға байланысты қабылдаулар бар. Жазбаны жоюға болмайды.', 'error')
        else:
            flash('Жазба жойылды.', 'success')
        return redirect(list_url(kind))
    return show_list(confirmation=record, confirmation_label=label, cancel_url=list_url(kind))


@app.get('/logs')
def logs():
    rows = query('SELECT * FROM patient_log ORDER BY id')
    return render_template('logs.html', rows=rows)


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=WEB_PORT)
