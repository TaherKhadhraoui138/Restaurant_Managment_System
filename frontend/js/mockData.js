// Phase 4 placeholder data (replaced with FastAPI calls in Phase 5)
window.MOCK_DATA = {
  products: [
    { id: "1", name: "Margherita Pizza", category: "Pizza", price: 12.5, description: "Tomato sauce, fresh mozzarella, basil", available: true },
    { id: "2", name: "Pepperoni Pizza", category: "Pizza", price: 14.5, description: "Crispy pepperoni, mozzarella, oregano", available: true },
    { id: "3", name: "Classic Smash Burger", category: "Burgers", price: 11.0, description: "Double beef patty, cheddar, house sauce", available: true },
    { id: "4", name: "Caesar Salad", category: "Salads", price: 8.5, description: "Romaine, parmesan, croutons", available: true },
    { id: "5", name: "Truffle Fries", category: "Sides", price: 5.5, description: "Hand-cut fries with truffle oil", available: true },
    { id: "6", name: "Fresh Lemonade", category: "Drinks", price: 3.5, description: "Freshly squeezed lemon with mint", available: true },
  ],
  orders: [
    {
      id: "101",
      customer_id: "1",
      customer_name: "Amine Benali",
      table_number: "T1",
      notes: "Extra crispy",
      status: "completed",
      items: [
        { product_id: "1", name: "Margherita Pizza", unit_price: 12.5, quantity: 1, subtotal: 12.5 },
        { product_id: "6", name: "Fresh Lemonade", unit_price: 3.5, quantity: 2, subtotal: 7.0 },
      ],
      total_amount: 19.5,
      created_at: Date.now() / 1000 - 3600,
      updated_at: Date.now() / 1000 - 1800,
    },
    {
      id: "102",
      customer_id: "2",
      customer_name: "Sara Mansouri",
      table_number: "T4",
      notes: "",
      status: "preparing",
      items: [
        { product_id: "3", name: "Classic Smash Burger", unit_price: 11.0, quantity: 2, subtotal: 22.0 },
        { product_id: "5", name: "Truffle Fries", unit_price: 5.5, quantity: 1, subtotal: 5.5 },
      ],
      total_amount: 27.5,
      created_at: Date.now() / 1000 - 600,
      updated_at: Date.now() / 1000 - 300,
    },
    {
      id: "103",
      customer_id: "3",
      customer_name: "Youssef Haddad",
      table_number: "T7",
      notes: "No onions",
      status: "pending",
      items: [
        { product_id: "2", name: "Pepperoni Pizza", unit_price: 14.5, quantity: 1, subtotal: 14.5 },
      ],
      total_amount: 14.5,
      created_at: Date.now() / 1000 - 120,
      updated_at: Date.now() / 1000 - 120,
    },
  ],
};
