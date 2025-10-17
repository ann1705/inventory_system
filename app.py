from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from collections import defaultdict
import secrets

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///inventory.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = secrets.token_hex(16)
db = SQLAlchemy(app)


# Models
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    products = db.relationship('Product', backref='category', lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Category {self.name}>'


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Product {self.name}>'


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    product_name = db.Column(db.String(200), nullable=False)
    quantity_sold = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    date_sold = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product', backref='sales')

    def __repr__(self):
        return f'<Sale {self.product_name}>'


# Routes
@app.route('/')
def home():
    categories = Category.query.all()
    return render_template('index.html', categories=categories)


@app.route('/products/<int:category_id>')
def view_products(category_id):
    category = Category.query.get_or_404(category_id)
    products = Product.query.filter_by(category_id=category_id).all()
    return render_template('products.html', category=category, products=products)


@app.route('/add_to_cart/<int:product_id>')
def add_to_cart(product_id):
    if 'cart' not in session:
        session['cart'] = []

    product = Product.query.get_or_404(product_id)
    cart = session['cart']

    # Check if product already in cart
    found = False
    for item in cart:
        if item['id'] == product_id:
            if item['quantity'] < product.quantity:
                item['quantity'] += 1
            found = True
            break

    if not found:
        cart.append({
            'id': product.id,
            'name': product.name,
            'price': product.price,
            'quantity': 1,
            'max_quantity': product.quantity
        })

    session['cart'] = cart
    return redirect(f'/products/{product.category_id}')


@app.route('/sales', methods=["GET", "POST"])
def sales():
    if request.method == "POST":
        cart = session.get('cart', [])

        if cart:
            for item in cart:
                product = Product.query.get(item['id'])
                if product and product.quantity >= item['quantity']:
                    new_sale = Sale(
                        product_id=product.id,
                        product_name=product.name,
                        quantity_sold=item['quantity'],
                        unit_price=item['price'],
                        total_price=item['price'] * item['quantity']
                    )
                    product.quantity -= item['quantity']
                    db.session.add(new_sale)

            try:
                db.session.commit()
                session['cart'] = []
                return redirect('/sales')
            except Exception as e:
                return f'Error: {e}'

    cart = session.get('cart', [])
    total = sum(item['price'] * item['quantity'] for item in cart)

    return render_template('sales.html', cart=cart, total=total)


@app.route('/update_cart/<int:product_id>', methods=["POST"])
def update_cart(product_id):
    cart = session.get('cart', [])
    quantity = int(request.form['quantity'])

    for item in cart:
        if item['id'] == product_id:
            if quantity <= 0:
                cart.remove(item)
            else:
                item['quantity'] = min(quantity, item['max_quantity'])
            break

    session['cart'] = cart
    return redirect('/sales')


@app.route('/clear_cart')
def clear_cart():
    session['cart'] = []
    return redirect('/sales')


@app.route('/inventory')
def inventory():
    # Get all sales grouped by month
    sales = Sale.query.order_by(Sale.date_sold.desc()).all()

    # Group sales by month
    monthly_sales = defaultdict(list)
    for sale in sales:
        month_key = sale.date_sold.strftime('%B %Y')
        monthly_sales[month_key].append(sale)

    # Get current inventory
    products = Product.query.all()

    return render_template('inventory.html',
                           monthly_sales=dict(monthly_sales),
                           products=products)


@app.route('/add', methods=["GET", "POST"])
def add():
    categories = Category.query.all()

    if request.method == "POST":
        action = request.form.get('action')

        if action == 'add_product':
            name = request.form['name']
            price = float(request.form['price'])
            quantity = int(request.form['quantity'])
            category_id = request.form['category_id']

            new_product = Product(name=name, price=price, quantity=quantity, category_id=category_id)
            try:
                db.session.add(new_product)
                db.session.commit()
                return redirect('/add')
            except Exception as e:
                return f'Error: {e}'

        elif action == 'add_category':
            cat_name = request.form['cat_name']
            new_category = Category(name=cat_name)
            try:
                db.session.add(new_category)
                db.session.commit()
                return redirect('/add')
            except Exception as e:
                return f'Error: {e}'

    products = Product.query.all()
    return render_template('add.html', categories=categories, products=products)


@app.route('/edit_product/<int:product_id>', methods=["GET", "POST"])
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)
    categories = Category.query.all()

    if request.method == "POST":
        product.name = request.form['name']
        product.price = float(request.form['price'])
        product.quantity = int(request.form['quantity'])
        product.category_id = request.form['category_id']

        try:
            db.session.commit()
            return redirect('/add')
        except Exception as e:
            return f'Error: {e}'

    return render_template('edit_product.html', product=product, categories=categories)


@app.route('/delete_product/<int:product_id>')
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    try:
        db.session.delete(product)
        db.session.commit()
        return redirect('/add')
    except Exception as e:
        return f'Error: {e}'


@app.route('/edit_category/<int:category_id>', methods=["GET", "POST"])
def edit_category(category_id):
    category = Category.query.get_or_404(category_id)

    if request.method == "POST":
        category.name = request.form['name']

        try:
            db.session.commit()
            return redirect('/add')
        except Exception as e:
            return f'Error: {e}'

    return render_template('edit_category.html', category=category)


@app.route('/delete_category/<int:category_id>')
def delete_category(category_id):
    category = Category.query.get_or_404(category_id)
    try:
        db.session.delete(category)
        db.session.commit()
        return redirect('/add')
    except Exception as e:
        return f'Error: {e}'


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)