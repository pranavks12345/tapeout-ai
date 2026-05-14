module c07_generate #(parameter int N = 4) (
    input  logic [N-1:0] a,
    input  logic [N-1:0] b,
    output logic [N-1:0] y
);
    genvar i;
    generate
        for (i = 0; i < N; i = i + 1) begin : g_bit
            assign y[i] = a[i] ^ b[i];
        end
    endgenerate
endmodule
