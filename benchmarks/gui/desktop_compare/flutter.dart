import 'dart:math';
import 'package:flutter/gestures.dart';
import 'package:flutter/widgets.dart';

void main() => runApp(const Directionality(
      textDirection: TextDirection.ltr,
      child: CompareView(),
    ));

class CompareView extends StatefulWidget {
  const CompareView({super.key});
  @override
  State<CompareView> createState() => _CompareViewState();
}

class _CompareViewState extends State<CompareView> {
  int offset = 0;
  bool selected = false;

  @override
  Widget build(BuildContext context) => Listener(
        behavior: HitTestBehavior.opaque,
        onPointerSignal: (event) {
          if (event is PointerScrollEvent) {
            setState(() {
              offset = max(0, offset + (event.scrollDelta.dy > 0 ? 1 : -1));
            });
          }
        },
        onPointerDown: (_) => setState(() => selected = !selected),
        child: CustomPaint(painter: Rows(offset, selected), size: Size.infinite),
      );
}

class Rows extends CustomPainter {
  final int offset;
  final bool selected;
  const Rows(this.offset, this.selected);

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint();
    for (var row = 0; row < 24; row++) {
      final y = (row * 20).toDouble();
      paint.color = (offset + row).isEven
          ? const Color(0xff22303e)
          : const Color(0xff161e26);
      canvas.drawRect(Rect.fromLTWH(0, y, size.width, 20), paint);
      final text = TextPainter(
        text: TextSpan(
          text: 'Item ${offset + row}',
          style: const TextStyle(
            fontFamily: 'Segoe UI', fontSize: 14, color: Color(0xffffffff),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      text.paint(canvas, Offset(48, y));
      text.dispose();
    }
    const green = Color(0xff00b050);
    const orange = Color(0xffff4000);
    canvas.drawRect(const Rect.fromLTWH(0, 0, 16, 16),
        paint..color = offset.isEven ? green : orange);
    canvas.drawRect(const Rect.fromLTWH(20, 0, 16, 16),
        paint..color = selected ? orange : green);
  }

  @override
  bool shouldRepaint(Rows oldDelegate) =>
      oldDelegate.offset != offset || oldDelegate.selected != selected;
}
