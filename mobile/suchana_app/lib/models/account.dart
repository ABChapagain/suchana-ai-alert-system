class Account {
  final String id, name, email, role;
  const Account({
    required this.id,
    required this.name,
    required this.email,
    required this.role,
  });
  factory Account.fromJson(Map<String, dynamic> json) => Account(
    id: json['id'] as String,
    name: json['name'] as String,
    email: json['email'] as String,
    role: json['role'] as String,
  );
}
