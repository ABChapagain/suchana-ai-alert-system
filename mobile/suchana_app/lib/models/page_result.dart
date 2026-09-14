class PageResult<T> {
  final List<T> items;
  final int page, total;
  const PageResult(this.items, this.page, this.total);
  factory PageResult.parse(
    Map<String, dynamic> json,
    T Function(Map<String, dynamic>) parse,
  ) => PageResult(
    (json['items'] as List)
        .map((item) => parse(item as Map<String, dynamic>))
        .toList(),
    json['page'] as int,
    json['total'] as int,
  );
}
