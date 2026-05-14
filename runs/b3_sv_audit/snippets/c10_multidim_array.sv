module c10_multidim_array (
    input  logic           clk,
    input  logic [1:0]     row,
    input  logic [1:0]     col,
    input  logic [7:0]     data_in,
    output logic [7:0]     data_out
);
    logic [7:0] mem [0:3][0:3];
    always_ff @(posedge clk) mem[row][col] <= data_in;
    assign data_out = mem[row][col];
endmodule
