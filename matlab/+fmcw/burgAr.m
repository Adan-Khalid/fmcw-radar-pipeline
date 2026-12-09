function a = burgAr(x, order)
%BURGAR AR coefficients by Burg's method, for one complex sequence.
%   a = fmcw.burgAr(x, order) returns a row [1 a1 ... a_order]; the prediction is
%   x(n) = -(a1 x(n-1) + ... + a_order x(n-order)).
%   Each order picks the reflection coefficient k that minimises the summed forward
%   and backward prediction error power:
%     k = -2 sum f(n) conj(b(n-1)) / sum (|f(n)|^2 + |b(n-1)|^2),
%   so |k| <= 1 and the predictor is stable. Same steps as burg() in
%   src/fmcwpipe/mitigation.py; arburg (Signal Processing Toolbox) gives the same
%   coefficients, which study_interference checks.

x = double(x(:)).';
a = 1;
f = x;
b = x;
for m = 1:order
    ff = f(2:end);
    bb = b(1:end - 1);
    den = sum(abs(ff) .^ 2 + abs(bb) .^ 2);
    if den > 0
        k = -2 * sum(ff .* conj(bb)) / den;
    else
        k = 0;
    end
    aExt = [a, 0];
    a = aExt + k * conj(fliplr(aExt));
    f = ff + k * bb;
    b = bb + conj(k) * ff;
end
end
